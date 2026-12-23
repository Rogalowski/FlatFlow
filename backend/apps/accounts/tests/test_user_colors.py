import json
from collections.abc import Callable
from datetime import date
from importlib import import_module

import pytest
from django.apps import apps
from django.core.management import call_command
from django.test import Client

from apps.accounts.colors import USER_COLOR_PALETTE
from apps.accounts.models import User
from apps.apartments import services as apt_services
from apps.apartments.models import Apartment, Room, Tenancy
from apps.apartments.schemas import TenancyCreateIn
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningTaskAssignment
from apps.expenses.models import SharedExpense

JSON = "application/json"


def test_palette_has_20_distinct_colors() -> None:
    assert len(USER_COLOR_PALETTE) == 20
    assert len(set(USER_COLOR_PALETTE)) == 20
    assert all(len(c) == 7 and c.startswith("#") and c == c.upper() for c in USER_COLOR_PALETTE)


def test_migration_gives_every_old_color_its_new_one(make_user: Callable[..., User]) -> None:
    migration = import_module("apps.accounts.migrations.0009_softer_user_colors")
    # After the next change of the palette this line moves to the test of its migration
    assert tuple(migration.NEW_COLORS.values()) == USER_COLOR_PALETTE
    users = [
        make_user(f"u{i}@example.com", color_hex=c) for i, c in enumerate(migration.NEW_COLORS)
    ]
    migration.recolor(apps, None)
    assert [User.objects.get(pk=u.pk).color_hex for u in users] == list(USER_COLOR_PALETTE)
    migration.restore(apps, None)
    assert [User.objects.get(pk=u.pk).color_hex for u in users] == list(migration.NEW_COLORS)


def test_users_get_distinct_colors_automatically(make_user: Callable[..., User]) -> None:
    users = [make_user(f"u{i}@example.com", f"User {i}") for i in range(6)]
    assert [u.color_hex for u in users] == list(USER_COLOR_PALETTE[:6])


def test_colors_endpoint_and_apartment_uniqueness(
    owner: User,
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    active_tenant = make_user("przemek@example.com", "Przemek")
    archived_tenant = make_user("lukasz@example.com", "Łukasz")
    outsider = make_user("other@example.com", "Obcy")
    other_apt = Apartment.objects.create(owner=outsider, name="Inne")

    make_tenancy(owner, rooms[0])
    make_tenancy(active_tenant, rooms[1], start=date(2026, 2, 1))
    make_tenancy(
        archived_tenant,
        rooms[2],
        start=date(2024, 9, 1),
        end=date(2024, 11, 18),
        status=Tenancy.Status.ARCHIVED,
    )

    client = api(active_tenant)
    options = client.get("/api/auth/colors/").json()
    assert len(options) == 20
    by_hex = {o["color_hex"]: o["taken_by"] for o in options}
    # Active owner and archived co-resident block their colors; own and outsider colors stay free.
    assert by_hex[owner.color_hex] == "Jacek"
    assert by_hex[archived_tenant.color_hex] == "Łukasz"
    assert by_hex[active_tenant.color_hex] is None
    assert other_apt.owner.color_hex in by_hex
    assert by_hex[outsider.color_hex] is None

    # Picking another resident's color (active or archived) is rejected with 409 color_taken.
    for blocked_color in (owner.color_hex, archived_tenant.color_hex):
        bad = client.patch(
            "/api/auth/me/",
            json.dumps({"color_hex": blocked_color}),
            content_type=JSON,
        )
        assert bad.status_code == 409
        assert bad.json()["code"] == "color_taken"

    # Picking a non-palette color fails validation (422).
    invalid = client.patch(
        "/api/auth/me/",
        json.dumps({"color_hex": "#123456"}),
        content_type=JSON,
    )
    assert invalid.status_code == 422

    # Picking a free color (even reusing the outsider's color from an unrelated apartment) works,
    # and the optional UI-wide theme flag persists across saves.
    chosen = USER_COLOR_PALETTE[10]
    ok = client.patch(
        "/api/auth/me/",
        json.dumps({"color_hex": chosen.lower(), "theme_from_color": True}),
        content_type=JSON,
    )
    assert ok.status_code == 200
    assert ok.json()["color_hex"] == chosen
    assert ok.json()["theme_from_color"] is True
    active_tenant.refresh_from_db()
    assert active_tenant.color_hex == chosen
    assert active_tenant.theme_from_color is True

    reverted = client.patch(
        "/api/auth/me/",
        json.dumps({"theme_from_color": False}),
        content_type=JSON,
    )
    assert reverted.status_code == 200
    assert reverted.json()["theme_from_color"] is False
    active_tenant.refresh_from_db()
    assert active_tenant.theme_from_color is False


def test_color_propagates_to_tenancies_expenses_and_cleaning(
    owner: User,
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    tenant = make_user("kamil@example.com", "Kamil")
    make_tenancy(owner, rooms[0])
    make_tenancy(tenant, rooms[1])
    SharedExpense.objects.create(
        apartment=apartment,
        paid_by=tenant,
        created_by=tenant,
        expense_date=date(2026, 3, 5),
        billing_year=2026,
        amount="25.00",
        description="Płyn",
    )
    duty = CleaningDutyType.objects.create(apartment=apartment, name="Kuchnia", is_default=True)
    slot = CleaningScheduleSlot.objects.create(
        apartment=apartment,
        week_start=date(2026, 3, 2),
        week_end=date(2026, 3, 8),
        iso_year=2026,
        iso_week=10,
    )
    assignment = CleaningTaskAssignment.objects.create(schedule_slot=slot, duty_type=duty)
    assignment.assigned_users.set([tenant])

    new_color = USER_COLOR_PALETTE[7]
    api(tenant).patch("/api/auth/me/", json.dumps({"color_hex": new_color}), content_type=JSON)

    client = api(owner)
    tenancies = client.get(f"/api/apartments/{apartment.pk}/tenancies/").json()
    assert any(t["user_id"] == tenant.pk and t["color_hex"] == new_color for t in tenancies)

    expenses = client.get(f"/api/apartments/{apartment.pk}/expenses/?year=2026").json()
    assert expenses[0]["paid_by_color"] == new_color

    summary = client.get(f"/api/apartments/{apartment.pk}/expenses/summary/?year=2026").json()
    resident_summary = next(r for r in summary["residents"] if r["user_id"] == tenant.pk)
    assert resident_summary["color_hex"] == new_color

    slots = client.get(f"/api/apartments/{apartment.pk}/cleaning-slots/").json()
    assert slots[0]["assignments"][0]["users"][0]["color_hex"] == new_color


def test_adding_tenancy_resolves_duplicate_user_color(
    owner: User, apartment: Apartment, rooms: list[Room], make_tenancy: Callable[..., Tenancy]
) -> None:
    make_tenancy(owner, rooms[0])
    collision_user = User.objects.create_user(
        email="collide@example.com",
        display_name="Nowy",
        color_hex=owner.color_hex,
    )
    stay = apt_services.add_tenancy(
        apartment,
        TenancyCreateIn(
            room_id=rooms[1].pk,
            email=collision_user.email,
            display_name="Nowy",
            last_name="Nowak",
            phone="+48600100200",
            start_date=date(2026, 5, 1),
            send_invite=False,
        ),
        today=date(2026, 5, 1),
    )
    stay.user.refresh_from_db()
    assert stay.user.color_hex != owner.color_hex
    assert stay.user.color_hex in USER_COLOR_PALETTE


@pytest.mark.django_db
def test_seeded_residents_all_have_distinct_palette_colors() -> None:
    User.objects.create_superuser(email="owner@example.com", display_name="Jacek")
    call_command("seed_history")

    colors = list(User.objects.values_list("color_hex", flat=True))
    assert len(colors) == 9
    assert len(set(colors)) == 9
    assert all(c in USER_COLOR_PALETTE for c in colors)
