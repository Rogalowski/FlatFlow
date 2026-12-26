"""Spec test 5: handover of a room and cutting the former tenant off after settlement."""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pytest
from django.core import mail
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from pytest_django import Settings

from apps.accounts.models import User
from apps.apartments.models import Apartment, OwnershipTransfer, Room, Tenancy
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningTaskAssignment
from apps.maintenance.models import MaintenanceItem
from apps.notifications.models import Notification

JSON = "application/json"


def tenancy_url(tenancy: Tenancy) -> str:
    return f"/api/apartments/{tenancy.apartment_id}/tenancies/{tenancy.pk}/"


def request_link(email: str) -> int:
    response = Client().post("/api/auth/request-link/", {"email": email}, content_type=JSON)
    return int(response.status_code)


@pytest.fixture
def kamil(make_user: Callable[..., User]) -> User:
    return make_user("kamil@example.com", "Kamil")


@pytest.fixture
def kamil_stay(kamil: User, rooms: list[Room], make_tenancy: Callable[..., Tenancy]) -> Tenancy:
    return make_tenancy(kamil, rooms[1], date(2026, 1, 1))


def test_spec5_handover_and_revoked_access(
    apartment: Apartment,
    owner: User,
    kamil: User,
    kamil_stay: Tenancy,
    api: Callable[[User], Client],
) -> None:
    owner_client = api(owner)
    kamil_client = api(kamil)
    apartment_url = f"/api/apartments/{apartment.pk}/"
    handover = {
        "end_date": "2026-09-30",
        "email": "przemek@example.com",
        "display_name": "Przemek",
        "last_name": "Nowak",
        "phone": "+48600100200",
    }

    response = owner_client.post(f"{tenancy_url(kamil_stay)}replace/", handover, content_type=JSON)

    assert response.status_code == 201
    archived, created = response.json()["archived"], response.json()["created"]
    assert (archived["status"], archived["end_date"]) == ("ARCHIVED", "2026-09-30")
    assert (created["display_name"], created["start_date"]) == ("Przemek", "2026-10-01")
    assert created["room_id"] == archived["room_id"] == kamil_stay.room_id
    assert mail.outbox[0].to == ["przemek@example.com"]

    # Archived but not cut off yet: Kamil still sees his history
    assert kamil_client.get(apartment_url).status_code == 200

    response = owner_client.post(
        f"{tenancy_url(kamil_stay)}revoke-access/", {"revoked": True}, content_type=JSON
    )
    assert response.status_code == 200
    assert response.json()["access_revoked"] is True
    assert response.json()["access_revoked_at"] is not None

    # No other apartment: his sessions end and he cannot get a Magic Link
    assert kamil_client.get(apartment_url).status_code == 401
    mail.outbox.clear()
    assert request_link(kamil.email) == 204
    assert mail.outbox == []
    # A session obtained in any other way still gets 403 for the apartment
    kamil.refresh_from_db()  # the revoke gave him a new session hash
    response = api(kamil).get(apartment_url)
    assert response.status_code == 403
    assert response.json()["code"] == "access_revoked"


def test_spec5_link_issued_before_revoking_no_longer_works(
    apartment: Apartment,
    owner: User,
    kamil: User,
    kamil_stay: Tenancy,
    api: Callable[[User], Client],
) -> None:
    owner_client = api(owner)
    owner_client.post(
        f"{tenancy_url(kamil_stay)}archive/", {"end_date": "2026-09-30"}, content_type=JSON
    )
    assert request_link(kamil.email) == 204
    token = str(mail.outbox[-1].body).split("token=")[1].split()[0]

    owner_client.post(
        f"{tenancy_url(kamil_stay)}revoke-access/", {"revoked": True}, content_type=JSON
    )

    response = Client().post("/api/auth/verify-token/", {"token": token}, content_type=JSON)
    assert response.status_code == 403
    assert response.json()["code"] == "access_revoked"


def test_with_public_signup_the_former_tenant_loses_only_the_apartment(
    apartment: Apartment,
    owner: User,
    kamil: User,
    kamil_stay: Tenancy,
    api: Callable[[User], Client],
    settings: Settings,
) -> None:
    settings.ALLOW_PUBLIC_SIGNUP = True
    owner_client = api(owner)
    kamil_client = api(kamil)
    owner_client.post(
        f"{tenancy_url(kamil_stay)}archive/", {"end_date": "2026-09-30"}, content_type=JSON
    )
    owner_client.post(
        f"{tenancy_url(kamil_stay)}revoke-access/", {"revoked": True}, content_type=JSON
    )

    # Still logged in, but the apartment is closed to him and gone from every list
    apartment_url = f"/api/apartments/{apartment.pk}/"
    response = kamil_client.get(apartment_url)
    assert (response.status_code, response.json()["code"]) == (403, "access_revoked")
    mail.outbox.clear()
    assert request_link(kamil.email) == 204
    token = str(mail.outbox[-1].body).split("token=")[1].split()[0]
    kamil_client = Client()
    response = kamil_client.post("/api/auth/verify-token/", {"token": token}, content_type=JSON)
    assert response.status_code == 200
    assert (response.json()["apartments"], response.json()["can_create_apartment"]) == ([], True)
    assert kamil_client.get("/api/apartments/").json() == []
    assert kamil_client.get(apartment_url).status_code == 403

    # He may start on his own
    response = kamil_client.post("/api/apartments/", {"name": "Moje"}, content_type=JSON)
    assert response.status_code == 201, response.json()
    assert [a["name"] for a in kamil_client.get("/api/apartments/").json()] == ["Moje"]


def test_removing_a_person_closes_every_way_back_to_the_apartment(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    kamil: User,
    kamil_stay: Tenancy,
    make_tenancy: Callable[..., Tenancy],
    make_user: Callable[..., User],
    api: Callable[[User], Client],
    offer: Callable[..., Any],
    settings: Settings,
) -> None:
    """An earlier stay in another room, a waiting offer of the apartment, the names at the
    colors: with public signup he still logs in."""
    settings.ALLOW_PUBLIC_SIGNUP = True
    archived = Tenancy.Status.ARCHIVED
    make_tenancy(kamil, rooms[2], date(2025, 1, 1), date(2025, 12, 31), archived)
    make_tenancy(make_user("marta@example.com", "Marta"), rooms[0])
    owner_client, kamil_client = api(owner), api(kamil)
    base = f"/api/apartments/{apartment.pk}"
    body = {"email": kamil.email, "display_name": "Kamil"}
    made = offer(owner_client, apartment.pk, body)
    assert made.status_code == 201, made.json()

    removed = owner_client.post(f"{tenancy_url(kamil_stay)}remove/", {}, content_type=JSON)

    assert removed.status_code == 200, removed.json()
    assert kamil_client.get(f"{base}/").status_code == 403
    assert kamil_client.get("/api/ownership-transfers/").json() == []
    answer = f"/api/ownership-transfers/{made.json()['id']}/respond/"
    accepted = kamil_client.post(answer, {"accept": True}, content_type=JSON)
    assert accepted.status_code == 404
    assert OwnershipTransfer.objects.get().status == OwnershipTransfer.Status.CANCELLED
    colors = kamil_client.get("/api/auth/colors/").json()
    assert {color["taken_by"] for color in colors} == {None}


def test_a_cut_off_person_gets_no_news_from_the_apartment(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    kamil: User,
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    """Cut off before the end of the stay: he still counts for the costs and the duties."""
    today = timezone.localdate()
    make_tenancy(owner, rooms[0])
    stay = make_tenancy(kamil, rooms[1])
    owner_client = api(owner)
    end = {"end_date": f"{today + timedelta(days=14)}"}
    owner_client.post(f"{tenancy_url(stay)}archive/", end, content_type=JSON)
    revoked = owner_client.post(
        f"{tenancy_url(stay)}revoke-access/", {"revoked": True}, content_type=JSON
    )
    assert revoked.status_code == 200, revoked.json()
    sunday = today + timedelta(days=6 - today.weekday())
    MaintenanceItem.objects.create(
        apartment=apartment, name="Filtr", last_done_date=today, interval_days=1
    )
    kitchen = CleaningDutyType.objects.create(apartment=apartment, name="Kuchnia")
    for monday, day in ((sunday - timedelta(days=6), today), (sunday + timedelta(days=1), None)):
        slot = CleaningScheduleSlot.objects.create(
            apartment=apartment,
            iso_year=monday.isocalendar().year,
            iso_week=monday.isocalendar().week,
            week_start=monday,
            week_end=monday + timedelta(days=6),
        )
        for person in (owner, kamil):
            duty = CleaningTaskAssignment.objects.create(
                schedule_slot=slot, duty_type=kitchen, assigned_date=day
            )
            duty.assigned_users.add(person)
    Notification.objects.all().delete()
    mail.outbox.clear()

    bought = {"amount": "20.00", "description": "Sól", "expense_date": f"{today}"}
    url = f"/api/apartments/{apartment.pk}/expenses/"
    assert owner_client.post(url, bought, content_type=JSON).status_code == 201
    call_command("send_reminders", now=f"{today}T09:00", verbosity=0)
    call_command("send_reminders", now=f"{sunday}T18:00", verbosity=0)
    his = CleaningTaskAssignment.objects.filter(assigned_users=owner).latest("pk")
    swap = {"source_assignment_id": his.pk, "target_user_id": kamil.pk}
    refused = owner_client.post("/api/cleaning-swaps/", swap, content_type=JSON)

    assert (refused.status_code, refused.json()["code"]) == (400, "invalid_target")
    assert list(Notification.objects.filter(recipient=kamil).values_list("event_type")) == []
    told = set(Notification.objects.filter(recipient=owner).values_list("event_type", flat=True))
    assert told == {"MAINTENANCE_DUE", "CLEANING_DAY", "CLEANING_WEEK"}
    assert {address for message in mail.outbox for address in message.to} == {owner.email}


def test_spec5_tenant_of_another_apartment_keeps_that_access(
    apartment: Apartment,
    owner: User,
    kamil: User,
    kamil_stay: Tenancy,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    other_owner = make_user("ola@example.com", "Ola")
    other = Apartment.objects.create(owner=other_owner, name="Loft")
    room = Room.objects.create(apartment=other, name="A")
    Tenancy.objects.create(
        apartment=other,
        room=room,
        user=kamil,
        role=Tenancy.Role.TENANT,
        start_date=date(2026, 10, 1),
        status=Tenancy.Status.ACTIVE,
    )
    owner_client = api(owner)
    kamil_client = api(kamil)
    owner_client.post(
        f"{tenancy_url(kamil_stay)}archive/", {"end_date": "2026-09-30"}, content_type=JSON
    )
    owner_client.post(
        f"{tenancy_url(kamil_stay)}revoke-access/", {"revoked": True}, content_type=JSON
    )

    response = kamil_client.get(f"/api/apartments/{apartment.pk}/")
    assert response.status_code == 403
    assert response.json()["code"] == "access_revoked"
    assert kamil_client.get(f"/api/apartments/{other.pk}/").status_code == 200
    assert [a["id"] for a in kamil_client.get("/api/apartments/").json()] == [other.pk]
    assert request_link(kamil.email) == 204
    assert len(mail.outbox) == 1


def test_spec5_access_can_be_restored(
    owner: User, kamil: User, kamil_stay: Tenancy, api: Callable[[User], Client]
) -> None:
    owner_client = api(owner)
    url = f"{tenancy_url(kamil_stay)}revoke-access/"
    owner_client.post(
        f"{tenancy_url(kamil_stay)}archive/", {"end_date": "2026-09-30"}, content_type=JSON
    )
    owner_client.post(url, {"revoked": True}, content_type=JSON)

    response = owner_client.post(url, {"revoked": False}, content_type=JSON)

    assert (response.json()["access_revoked"], response.json()["access_revoked_at"]) == (
        False,
        None,
    )
    assert request_link(kamil.email) == 204
    assert len(mail.outbox) == 1


def test_spec5_only_archived_tenant_stays_can_be_cut_off(
    owner: User,
    kamil: User,
    kamil_stay: Tenancy,
    rooms: list[Room],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    owner_client = api(owner)
    response = owner_client.post(f"{tenancy_url(kamil_stay)}revoke-access/", {}, content_type=JSON)
    assert response.json()["code"] == "tenancy_not_archived"

    own = make_tenancy(
        owner, rooms[0], date(2025, 1, 1), date(2025, 12, 31), Tenancy.Status.ARCHIVED
    )
    response = owner_client.post(f"{tenancy_url(own)}revoke-access/", {}, content_type=JSON)
    assert response.json()["code"] == "owner_tenancy"

    response = api(kamil).post(f"{tenancy_url(kamil_stay)}revoke-access/", {}, content_type=JSON)
    assert response.status_code == 403
