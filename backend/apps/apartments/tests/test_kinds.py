"""Stage 13: the kind of an apartment, its modules, managers and people without an account."""

from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from itertools import chain
from typing import Any

import pytest
from django.core import mail
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import request_login_link
from apps.apartments.models import Apartment, ApartmentKind, ApartmentModule, Room, Tenancy
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningTaskAssignment
from apps.notifications.services import notify
from apps.utilities.models import BillingPeriod, UtilityParticipantShare

JSON = "application/json"
Kind = ApartmentKind


def home(client: Client, kind: str = "FAMILY", **fields: Any) -> dict[str, Any]:
    response = client.post("/api/apartments/", {"name": "Dom", "kind": kind} | fields, JSON)
    assert response.status_code == 201, response.json()
    return dict(response.json())


def add(client: Client, apartment_id: int, name: str, **fields: Any) -> Any:
    room = Room.objects.filter(apartment=apartment_id).first()
    assert room is not None
    body = {"room_id": room.pk, "display_name": name, "start_date": "2026-01-01"} | fields
    return client.post(f"/api/apartments/{apartment_id}/tenancies/", body, JSON)


# --- Creating ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "language", "room"),
    [("FAMILY", "pl", "Dom"), ("FAMILY", "en", "Home"), ("SHARED", "pl", "Pokój 1")],
)
def test_a_family_and_flatmates_start_with_a_room_and_the_creator(
    owner: User, api: Callable[[User], Client], kind: str, language: str, room: str
) -> None:
    owner.preferred_language = language
    owner.save()
    made = home(api(owner), kind)
    assert (made["kind"], len(made["modules"])) == (kind, 5)
    stay = Tenancy.objects.get(apartment=made["id"])
    today = timezone.localdate()
    first = date(today.year, 1, 1) if kind == "FAMILY" else today.replace(day=1)
    assert (stay.user, stay.role, stay.status) == (owner, "OWNER_RESIDENT", "ACTIVE")
    assert (stay.start_date, stay.monthly_rent) == (first, None)
    assert (stay.room.name, stay.room.cost_weight) == (room, Decimal("1.0000"))


def test_a_rental_starts_empty_and_modules_are_checked(
    owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    made = client.post("/api/apartments/", {"name": "Kawalerka"}, JSON).json()
    assert made["kind"] == "RENTAL"
    assert not Tenancy.objects.exists()
    assert not Room.objects.exists()

    # In the app's order, each once; at least one, only known ones
    picked = home(client, modules=["WASTE", "EXPENSES", "WASTE"])
    assert picked["modules"] == ["EXPENSES", "WASTE"]
    for bad in ([], ["GARDEN"], None):
        body = {"name": "X", "kind": "FAMILY", "modules": bad}
        assert client.post("/api/apartments/", body, JSON).status_code == 422
    url = f"/api/apartments/{picked['id']}/"
    assert client.patch(url, {"modules": []}, JSON).status_code == 422
    assert client.patch(url, {"modules": ["CLEANING"]}, JSON).json()["modules"] == ["CLEANING"]


def test_the_migration_keeps_older_apartments_as_rentals_with_everything(
    apartment: Apartment,
) -> None:
    """The column defaults are what the migration gives to the existing rows."""
    fields = {f.name: f for f in Apartment._meta.get_fields() if hasattr(f, "default")}
    assert fields["kind"].default == "RENTAL"
    assert apartment.modules == ["BILLING", "EXPENSES", "CLEANING", "MAINTENANCE", "WASTE"]


# --- Changing the kind and the modules ---------------------------------------------------------


def test_a_rental_without_rooms_becomes_a_family_with_one(
    owner: User, api: Callable[[User], Client]
) -> None:
    """The rooms are hidden in a family, so there has to be one to live in."""
    client = api(owner)
    made = home(client, "RENTAL")
    url = f"/api/apartments/{made['id']}/"
    for _ in range(2):
        assert client.patch(url, {"kind": "FAMILY"}, JSON).json()["kind"] == "FAMILY"
    assert [r.name for r in Room.objects.all()] == ["Dom"]
    assert add(client, made["id"], "Zosia").status_code == 201


@pytest.mark.parametrize(
    "change", [{"kind": "FAMILY"}, {"modules": ["EXPENSES"]}, {"kind": "FAMILY", "name": "X"}]
)
def test_unpaid_bills_stop_hiding_them(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
    change: dict[str, Any],
) -> None:
    stay = make_tenancy(make_user("kamil@example.com", "Kamil"), rooms[1])
    period = BillingPeriod.objects.create(
        apartment=apartment,
        year=2026,
        month=6,
        date_from=date(2026, 6, 1),
        date_to=date(2026, 6, 30),
        days_in_month=30,
        status="PUBLISHED",
    )
    share = UtilityParticipantShare.objects.create(
        billing_period=period,
        tenancy=stay,
        days_present=30,
        room_weight_snapshot=Decimal("1"),
        effective_weight_snapshot=Decimal("1"),
        media_total=Decimal("100"),
        rent_amount=Decimal("0"),
        grand_total=Decimal("100"),
        remaining_amount=Decimal("100"),
    )
    client, url = api(owner), f"/api/apartments/{apartment.pk}/"
    refused = client.patch(url, change, JSON)
    assert (refused.status_code, refused.json()["code"]) == (409, "unpaid_shares")
    # Something else, or flatmates instead of a rental: nothing is hidden
    assert client.patch(url, {"kind": "SHARED", "address": "Długa 1"}, JSON).status_code == 200

    # Reopened with a part paid: still owed
    period.status, share.payment_status = "DRAFT", "PARTIAL"
    period.save()
    share.save()
    assert client.patch(url, change, JSON).status_code == 409
    share.payment_status = "PAID"
    share.save()
    assert client.patch(url, change, JSON).status_code == 200


@pytest.mark.parametrize("kind", ["SHARED", "RENTAL"])
def test_people_without_an_account_keep_the_family(
    owner: User, api: Callable[[User], Client], kind: str
) -> None:
    """Elsewhere they would get bills nobody reads."""
    client = api(owner)
    flat = home(client, "FAMILY")
    zosia = add(client, flat["id"], "Zosia").json()["id"]
    url = f"/api/apartments/{flat['id']}/"
    refused = client.patch(url, {"kind": kind}, JSON)
    assert (refused.status_code, refused.json()["code"]) == (409, "people_without_account")
    assert client.patch(url, {"kind": "FAMILY", "name": "Dom"}, JSON).status_code == 200
    client.patch(f"{url}tenancies/{zosia}/", {"email": "zosia@example.com"}, JSON)
    assert client.patch(url, {"kind": kind}, JSON).status_code == 200


def test_a_family_shows_old_rents_to_the_owner_only(
    owner: User, api: Callable[[User], Client], join: Callable[[str], User]
) -> None:
    client = api(owner)
    flat = home(client, "SHARED")
    add(client, flat["id"], "Ola", email="ola@example.com", manages=["BILLING"])
    Room.objects.update(base_rent_monthly=Decimal(900))
    ola, url = api(join("ola@example.com")), f"/api/apartments/{flat['id']}/"
    assert ola.get(f"{url}rooms/").json()[0]["base_rent_monthly"] == "900.00"
    client.patch(url, {"kind": "FAMILY"}, JSON)
    assert ola.get(f"{url}rooms/").json()[0]["base_rent_monthly"] is None
    assert client.get(f"{url}rooms/").json()[0]["base_rent_monthly"] == "900.00"


def test_a_change_to_a_rental_takes_the_managers_role_for_good(
    owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    flat = home(client, "SHARED")
    added = add(client, flat["id"], "Ola", email="ola@example.com", manages=["WASTE", "BILLING"])
    assert added.json()["manages"] == ["BILLING", "WASTE"]
    url = f"/api/apartments/{flat['id']}/"
    client.patch(url, {"kind": "RENTAL"}, JSON)
    client.patch(url, {"kind": "SHARED"}, JSON)
    assert Tenancy.objects.get(pk=added.json()["id"]).manages == []


# --- Managers ----------------------------------------------------------------------------------


Case = tuple[str, str, dict[str, Any]]
EVERYTHING = list(ApartmentModule.values)


def _cases(apartment_id: int) -> dict[str, list[Case]]:
    """Every endpoint a manager may use, by the part of the app it belongs to; the ids do not
    exist: the role is checked first."""
    base = f"/api/apartments/{apartment_id}"
    tariff = {
        "utility_service_id": 1,
        "name": "T",
        "valid_from": "2026-01-01",
        "vat_rate": "0.08",
        "split_method": "EQUAL",
        "components": [
            {"name": "Stała", "component_type": "FIXED_MONTHLY_FLAT", "unit_price_net": "10"}
        ],
    }
    reading: dict[str, Any] = {"utility_service_id": 1}
    period = f"{base}/billing-periods/999999"
    return {
        "BILLING": [
            ("post", f"{base}/utilities/", {"code": "CUSTOM", "name": "Z", "unit": "kWh"}),
            ("patch", f"{base}/utilities/999999/", {"name": "Y"}),
            ("delete", f"{base}/utilities/999999/", {}),
            ("post", f"{base}/meters/", {"utility_service_id": 1, "name": "M"}),
            ("patch", f"{base}/meters/999999/", {"name": "M"}),
            ("delete", f"{base}/meters/999999/", {}),
            ("post", f"{base}/tariffs/", tariff),
            ("patch", f"{base}/tariffs/999999/", {"name": "T"}),
            ("delete", f"{base}/tariffs/999999/", {}),
            ("post", f"{base}/tariffs/999999/clone/", {"valid_from": "2026-02-01"}),
            ("post", f"{base}/billing-periods/", {"year": 2026, "month": 1}),
            ("patch", f"{period}/", {"notes": "x"}),
            ("delete", f"{period}/", {}),
            ("get", f"{period}/reading-suggestions/", {}),
            ("post", f"{period}/recalculate/", {}),
            ("post", f"{period}/publish/", {}),
            ("post", f"{period}/reopen/", {}),
            ("post", f"{period}/entries/", reading),
            ("patch", f"{period}/entries/1/", {}),
            ("delete", f"{period}/entries/1/", {}),
        ],
        "EXPENSES": [
            ("post", f"{base}/expenses/equalize-join/", {"user_id": 999999}),
            ("post", f"{base}/expenses/rollover-year/", {"billing_year": 2025}),
        ],
        "CLEANING": [
            ("post", f"{base}/cleaning-duties/", {"name": "Okna"}),
            ("patch", f"{base}/cleaning-duties/999999/", {"name": "Okna"}),
            ("delete", f"{base}/cleaning-duties/999999/", {}),
            ("post", f"{base}/cleaning-slots/", {"week_start": "2026-06-08"}),
            ("put", f"{base}/cleaning-week/", {"week_starts_on": 0}),
            (
                "post",
                f"{base}/cleaning-slots/generate-rotation/",
                {"week_start": "2026-06-08", "weeks": 1, "duty_type_id": 999999},
            ),
            ("post", f"{base}/cleaning-slots/copy-week/", {"week_start": "2026-06-08"}),
            ("patch", f"{base}/cleaning-slots/999999/", {"note": "x"}),
            ("delete", f"{base}/cleaning-slots/999999/", {}),
            (
                "post",
                f"{base}/cleaning-slots/999999/assignments/",
                {"duty_type_id": 1, "user_ids": [1]},
            ),
            ("patch", f"{base}/cleaning-assignments/999999/", {"note": "x"}),
            ("delete", f"{base}/cleaning-assignments/999999/", {}),
        ],
        "MAINTENANCE": [
            ("post", f"{base}/maintenance/", {"name": "Filtr"}),
            ("patch", f"{base}/maintenance/999999/", {"name": "Filtr"}),
            ("delete", f"{base}/maintenance/999999/", {}),
        ],
        "WASTE": [
            ("post", f"{base}/waste/", {"pickups": [{"fraction": "BIO", "date": "2026-06-08"}]}),
            ("patch", f"{base}/waste/999999/", {"date": "2026-06-09"}),
            ("delete", f"{base}/waste/999999/", {}),
            ("delete", f"{base}/waste/?fraction=BIO", {}),
        ],
    }


def _owner_only(apartment_id: int, tenancy_id: int) -> list[Case]:
    base = f"/api/apartments/{apartment_id}"
    stay = f"{base}/tenancies/{tenancy_id}"
    new = {"room_id": 1, "display_name": "X", "start_date": "2026-01-01"}
    return [
        ("patch", f"{base}/", {"bank_account_iban": "61109010140000071219812874"}),
        ("post", f"{base}/payment-code/", {"bank_account_iban": ""}),
        ("patch", f"{base}/", {"kind": "RENTAL"}),
        ("patch", f"{base}/", {"modules": ["WASTE"]}),
        ("delete", f"{base}/", {}),
        ("post", f"{base}/rooms/", {"name": "X"}),
        ("post", f"{base}/tenancies/", new),
        ("patch", f"{stay}/", {"manages": ["WASTE"]}),
        ("patch", f"{stay}/", {"email": "x@example.com"}),
        ("post", f"{stay}/archive/", {"end_date": "2026-01-31"}),
        ("post", f"{stay}/replace/", {"end_date": "2026-01-31", "display_name": "X"}),
        ("post", f"{stay}/invite/", {}),
        ("post", f"{stay}/remove/", {}),
        ("post", f"{stay}/revoke-access/", {}),
        ("post", f"{base}/transfer-code/", {"email": "x@example.com"}),
        (
            "post",
            f"{base}/transfer/",
            {"email": "x@example.com", "display_name": "X", "code": "12345678"},
        ),
    ]


def _send(client: Client, method: str, url: str, body: dict[str, Any]) -> tuple[int, str]:
    response = client.get(url) if method == "get" else getattr(client, method)(url, body, JSON)
    data = response.json() if response.content else {}
    return response.status_code, data.get("code", "") if isinstance(data, dict) else ""


@pytest.mark.parametrize("kind", ["SHARED", "FAMILY", "RENTAL"])
def test_a_manager_of_everything_edits_it_but_not_the_settings(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
    kind: str,
) -> None:
    apartment.kind = kind
    apartment.save()
    ola, kamil = make_user("ola@example.com", "Ola"), make_user("kamil@example.com", "Kamil")
    stay = make_tenancy(ola, rooms[1])
    Tenancy.objects.filter(pk=stay.pk).update(manages=EVERYTHING)  # in a rental: not by the API
    resident = make_tenancy(kamil, rooms[2])
    stranger = api(make_user("obcy@example.com"))
    manager, plain, leader = api(ola), api(kamil), api(owner)

    rental = kind == "RENTAL"
    refused = (403, "manager_required")
    for case in chain.from_iterable(_cases(apartment.pk).values()):
        assert _send(stranger, *case) == (404, "not_found"), case
        assert _send(plain, *case) == refused, case
        status, code = _send(manager, *case)
        assert ((status, code) == refused) is rental, case
        assert status != 422, case  # the body is fine: the answer is about the role
        assert _send(leader, *case)[0] != 403, case
    for case in _owner_only(apartment.pk, resident.pk):
        for client in (manager, plain):
            assert _send(client, *case) == (403, "owner_required"), case

    me = manager.get("/api/auth/me/").json()["apartments"][0]
    assert (me["is_owner"], me["manages"], me["kind"]) == (
        False,
        [] if rental else EVERYTHING,
        kind,
    )
    assert leader.get("/api/auth/me/").json()["apartments"][0]["manages"] == EVERYTHING


@pytest.mark.parametrize("part", EVERYTHING)
def test_a_manager_of_one_part_edits_only_that_part(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
    part: str,
) -> None:
    apartment.kind = Kind.SHARED
    apartment.save()
    ola = make_user("ola@example.com", "Ola")
    stay = make_tenancy(ola, rooms[1])
    Tenancy.objects.filter(pk=stay.pk).update(manages=[part])
    client, refused = api(ola), (403, "manager_required")
    assert client.get("/api/auth/me/").json()["apartments"][0]["manages"] == [part]
    for other, cases in _cases(apartment.pk).items():
        for case in cases:
            assert (_send(client, *case) == refused) is (other != part), case

    # A part switched off is not hers either, and comes back with the part
    used = [m for m in EVERYTHING if m != part]
    Apartment.objects.update(modules=used)
    assert client.get("/api/auth/me/").json()["apartments"][0]["manages"] == []
    for case in _cases(apartment.pk)[part]:
        assert _send(client, *case) == refused, case


def test_only_a_manager_of_the_bills_sees_the_money_of_the_others(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    """The shares, exclusions, rooms and what is to be collected: not for a manager of any other
    part; past stays only where the work needs them (the bills and the rota)."""
    apartment.kind = Kind.SHARED
    apartment.save()
    ola, kamil = make_user("ola@example.com", "Ola"), make_user("kamil@example.com", "Kamil")
    stay = make_tenancy(ola, rooms[1])
    others = make_tenancy(kamil, rooms[2])
    gone = make_tenancy(make_user("jan@example.com", "Jan"), rooms[0])
    Tenancy.objects.filter(pk=gone.pk).update(status="ARCHIVED", end_date=date(2026, 1, 31))
    period = BillingPeriod.objects.create(
        apartment=apartment,
        year=2026,
        month=6,
        date_from=date(2026, 6, 1),
        date_to=date(2026, 6, 30),
        days_in_month=30,
        label="Czerwiec 2026",
        status="PUBLISHED",
    )
    for tenancy in (stay, others):
        share = UtilityParticipantShare.objects.create(
            billing_period=period,
            tenancy=tenancy,
            days_present=30,
            room_weight_snapshot=Decimal("0.5"),
            effective_weight_snapshot=Decimal("0.5"),
            media_total=Decimal(50),
            grand_total=Decimal(50),
            remaining_amount=Decimal(50),
        )
    base = f"/api/apartments/{apartment.pk}"
    client = api(ola)
    for part in EVERYTHING:
        Tenancy.objects.filter(pk=stay.pk).update(manages=[part])
        bills = part == "BILLING"
        shares = client.get(f"{base}/billing-periods/{period.pk}/").json()["shares"]
        assert len(shares) == (2 if bills else 1), part
        assert len(client.get(f"{base}/rooms/").json()) == (3 if bills else 1), part
        tile = client.get(f"{base}/dashboard/").json()["payments"]
        assert tile["to_collect"] == ("50.00" if bills else None), part
        for case in (
            ("get", f"/api/tenancies/{others.pk}/exclusions/", {}),
            (
                "post",
                f"/api/shares/{share.pk}/payments/",
                {"amount": "1.00", "paid_at": "2026-07-01"},
            ),
        ):
            assert (_send(client, *case)[0] < 400) is bills, (part, case)
        people = client.get(f"{base}/tenancies/").json()
        assert len(people) == (3 if part in ("BILLING", "CLEANING") else 2), part


def test_only_a_manager_of_the_purchases_changes_what_others_bought(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    apartment.kind = Kind.SHARED
    apartment.save()
    ola, kamil = make_user("ola@example.com", "Ola"), make_user("kamil@example.com", "Kamil")
    stay = make_tenancy(ola, rooms[1])
    make_tenancy(kamil, rooms[2])
    url, day = f"/api/apartments/{apartment.pk}/expenses/", timezone.localdate().isoformat()
    bought = {"expense_date": day, "amount": "20.00", "description": "Kawa"}
    his = api(kamil).post(url, bought, JSON).json()["id"]
    client = api(ola)

    def answers(part: str) -> tuple[int, ...]:
        Tenancy.objects.filter(pk=stay.pk).update(manages=[part])
        adjustment = bought | {"entry_type": "ADJUSTMENT", "paid_by_id": kamil.pk}
        return (
            client.post(url, bought, JSON).status_code,  # her own: always
            client.post(url, adjustment, JSON).status_code,
            client.patch(f"{url}{his}/", {"amount": "21.00"}, JSON).status_code,
        )

    assert [answers(part) for part in EVERYTHING if part != "EXPENSES"] == [(201, 403, 403)] * 4
    assert answers("EXPENSES") == (201, 201, 200)


def test_the_role_lasts_as_long_as_the_stay(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    apartment.kind = Kind.SHARED
    apartment.save()
    ola = make_user("ola@example.com", "Ola")
    stay = make_tenancy(ola, rooms[1])
    url = f"/api/apartments/{apartment.pk}/maintenance/"

    def allowed(**fields: Any) -> bool:
        defaults = {"manages": ["MAINTENANCE"], "status": "ACTIVE", "end_date": None}
        Tenancy.objects.filter(pk=stay.pk).update(
            **defaults | {"start_date": date(2026, 1, 1)} | fields
        )
        return bool(api(ola).post(url, {"name": "Filtr"}, JSON).status_code == 201)

    today = timezone.localdate()
    assert allowed()
    assert allowed(end_date=today)
    assert not allowed(manages=[])
    assert not allowed(end_date=date(2026, 1, 31))
    assert not allowed(status="ARCHIVED", end_date=today)
    assert not allowed(start_date=date(today.year + 1, 1, 1))


def test_the_owner_picks_managers_but_never_in_a_rental(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    stay = make_tenancy(make_user("ola@example.com", "Ola"), rooms[1])
    client, url = api(owner), f"/api/apartments/{apartment.pk}/tenancies/{stay.pk}/"
    refused = client.patch(url, {"manages": ["WASTE"]}, JSON)
    assert (refused.status_code, refused.json()["code"]) == (400, "no_managers_in_rental")
    apartment.kind = Kind.SHARED
    apartment.save()
    picked = client.patch(url, {"manages": ["WASTE", "CLEANING", "WASTE"]}, JSON)
    assert picked.json()["manages"] == ["CLEANING", "WASTE"]  # in the app's order, each once
    for bad in (["SETTINGS"], None, "WASTE"):
        assert client.patch(url, {"manages": bad}, JSON).status_code == 422
    assert client.patch(url, {"monthly_rent": None}, JSON).json()["manages"] == [
        "CLEANING",
        "WASTE",
    ]
    assert client.patch(url, {"manages": []}, JSON).json()["manages"] == []


@pytest.mark.django_db(transaction=True)
def test_the_migration_turns_the_role_into_parts_and_back(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> None:
    """A manager of before keeps every part; back, one of some parts does not get the others."""
    stays = [make_tenancy(make_user(f"{n}@example.com", n), rooms[1]) for n in ("ola", "jan")]
    Tenancy.objects.filter(pk=stays[0].pk).update(manages=EVERYTHING)
    Tenancy.objects.filter(pk=stays[1].pk).update(manages=["WASTE"])

    def migrate(name: str) -> dict[int, Any]:
        executor = MigrationExecutor(connection)
        executor.migrate([("apartments", name)])
        old = executor.loader.project_state([("apartments", name)]).apps
        field = "is_manager" if name.startswith("0004") else "manages"
        rows = old.get_model("apartments", "Tenancy").objects.values_list("pk", field)
        return dict(rows)

    try:
        before = migrate("0004_kind_modules_managers")
        after = migrate("0005_manager_parts")
    finally:  # the next tests need the current tables
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes("apartments"))
    assert before == {stays[0].pk: True, stays[1].pk: False}
    assert after == {stays[0].pk: EVERYTHING, stays[1].pk: []}


def test_a_manager_sees_the_people_without_their_contact_data(
    owner: User, api: Callable[[User], Client], join: Callable[[str], User]
) -> None:
    client = api(owner)
    flat = home(client, "SHARED")
    add(client, flat["id"], "Ola", email="ola@example.com", manages=EVERYTHING)
    add(client, flat["id"], "Kamil", email="kamil@example.com", monthly_rent="900.00")
    seen = {
        t["display_name"]: t
        for t in api(join("ola@example.com")).get(f"/api/apartments/{flat['id']}/tenancies/").json()
    }
    assert seen["Kamil"]["email"] is None
    assert seen["Kamil"]["monthly_rent"] is None
    assert seen["Ola"]["email"] == "ola@example.com"


# --- People without an account -----------------------------------------------------------------


def test_a_child_by_name_only_gets_an_account_later(
    owner: User, client: Client, api: Callable[[User], Client]
) -> None:
    leader = api(owner)
    family = home(leader)
    zosia = add(leader, family["id"], "Zosia").json()
    assert (zosia["has_account"], zosia["email"], zosia["last_name"]) == (False, None, None)
    child = User.objects.get(display_name="Zosia")
    assert child.email.endswith("@no-account.invalid")

    # No mail, no login: not even for somebody who knows the placeholder
    assert request_login_link(child.email, "10.0.0.1") is None
    notify(child, "ACTIVITY", {"actor": "Jacek", "kind": "X", "label": "", "details": ""})
    notify(child, "MAINTENANCE_DUE", {"item": "Filtr", "due": date(2026, 6, 1)}, email=True)
    stay = f"/api/apartments/{family['id']}/tenancies/{zosia['id']}/"
    refused = leader.post(f"{stay}invite/")
    assert (refused.status_code, refused.json()["code"]) == (400, "email_required")
    assert mail.outbox == []

    # The address of somebody living here: refused, and nothing changes
    taken = leader.patch(stay, {"email": owner.email.upper()}, JSON)
    assert (taken.status_code, taken.json()["code"]) == (409, "email_taken")
    child.refresh_from_db()
    assert (child.has_account, child.invited_email) == (False, "")

    added = leader.patch(stay, {"email": "zosia@example.com"}, JSON).json()
    assert (added["has_account"], added["invited"], added["email"]) == (
        False,
        True,
        "zosia@example.com",
    )
    assert [m.to for m in mail.outbox] == [["zosia@example.com"]]
    token = mail.outbox[0].body.split("token=")[1].split()[0]
    opened = client.post("/api/auth/verify-token/", {"token": token}, JSON).json()
    assert (opened["display_name"], len(opened["apartments"])) == ("Zosia", 1)
    assert not child.notifications.exists()  # old duties, not news

    again = leader.patch(stay, {"email": "inna@example.com"}, JSON)
    assert (again.status_code, again.json()["code"]) == (409, "email_set")


def test_only_a_person_without_an_account_is_renamed(
    owner: User, api: Callable[[User], Client], join: Callable[[str], User]
) -> None:
    """Nobody else can correct their name; with an account it is theirs alone."""
    leader = api(owner)
    family = home(leader)
    zosia = add(leader, family["id"], "Zosja").json()
    stay = f"/api/apartments/{family['id']}/tenancies/{zosia['id']}/"
    assert leader.patch(stay, {"display_name": "Zosia"}, JSON).json()["display_name"] == "Zosia"
    both = {"display_name": "Zofia", "email": "zofia@example.com"}
    assert leader.patch(stay, both, JSON).json()["display_name"] == "Zofia"
    join("zofia@example.com")
    refused = leader.patch(stay, {"display_name": "Basia"}, JSON)
    assert (refused.status_code, refused.json()["code"]) == (409, "profile_field_set")


def test_a_duty_is_not_swapped_with_somebody_who_cannot_answer(
    owner: User, api: Callable[[User], Client]
) -> None:
    leader = api(owner)
    family = home(leader)
    child = add(leader, family["id"], "Zosia").json()["user_id"]
    today = timezone.localdate()
    monday = today - timedelta(days=today.weekday())
    slot = CleaningScheduleSlot.objects.create(
        apartment_id=family["id"],
        week_start=monday,
        week_end=monday + timedelta(days=6),
        iso_year=monday.isocalendar().year,
        iso_week=monday.isocalendar().week,
    )
    duty = CleaningTaskAssignment.objects.create(
        schedule_slot=slot,
        duty_type=CleaningDutyType.objects.create(apartment_id=family["id"], name="Kuchnia"),
    )
    duty.assigned_users.add(owner)
    body = {"source_assignment_id": duty.pk, "target_user_id": child}
    refused = leader.post("/api/cleaning-swaps/", body, JSON)
    assert (refused.status_code, refused.json()["code"]) == (400, "invalid_target")


def test_the_signup_never_opens_a_nameless_person(
    owner: User,
    client: Client,
    api: Callable[[User], Client],
    offer: Callable[..., Any],
    settings: Any,
) -> None:
    settings.ALLOW_PUBLIC_SIGNUP = True
    leader = api(owner)
    add(leader, home(leader)["id"], "Zosia")
    child = User.objects.get(display_name="Zosia")
    body = {"email": child.email, "display_name": "X"}
    assert client.post("/api/auth/signup/", body, JSON).status_code == 204
    assert mail.outbox == []
    # Nor does an apartment go to one
    assert (
        offer(leader, Apartment.objects.get().pk, body).json()["code"] == "transfer_inactive_user"
    )


@pytest.mark.parametrize("kind", ["SHARED", "RENTAL"])
def test_only_a_family_takes_people_without_an_address(
    owner: User, api: Callable[[User], Client], kind: str
) -> None:
    client = api(owner)
    flat = home(client, kind)
    if kind == "RENTAL":
        Room.objects.create(apartment_id=flat["id"], name="P1", cost_weight=Decimal("1"))
    refused = add(client, flat["id"], "Zosia")
    assert (refused.status_code, refused.json()["code"]) == (400, "email_required")
    # The last name and the phone: a tenant of a rental only, never the owner himself
    tenant = add(client, flat["id"], "Ola", email="ola@example.com")
    expected = (400, "person_data_required") if kind == "RENTAL" else (201, None)
    assert (tenant.status_code, tenant.json().get("code")) == expected
    if kind == "RENTAL":
        assert add(client, flat["id"], "Jacek", email=owner.email).status_code == 201


def test_a_trial_family_goes_with_its_nameless_people(
    owner: User, api: Callable[[User], Client], join: Callable[[str], User]
) -> None:
    client = api(owner)
    family = home(client)
    add(client, family["id"], "Zosia")
    add(client, family["id"], "Babcia", email="babcia@example.com")  # has not joined
    child = User.objects.get(display_name="Zosia")
    slot = CleaningScheduleSlot.objects.create(
        apartment_id=family["id"],
        week_start=date(2026, 6, 8),
        week_end=date(2026, 6, 14),
        iso_year=2026,
        iso_week=24,
    )
    duty = CleaningDutyType.objects.create(apartment_id=family["id"], name="Kuchnia")
    task = CleaningTaskAssignment.objects.create(schedule_slot=slot, duty_type=duty)
    task.assigned_users.set([child])
    assert client.get("/api/auth/me/deletion/").json()["blockers"] == []
    assert client.delete(f"/api/apartments/{family['id']}/").status_code == 204
    assert not Apartment.objects.exists()
    assert not Tenancy.objects.exists()
    assert list(User.objects.all()) == [owner]

    # With somebody who has an account it stays
    family = home(client)
    add(client, family["id"], "Ola", email="ola@example.com")
    join("ola@example.com")
    kept = client.delete(f"/api/apartments/{family['id']}/")
    assert (kept.status_code, kept.json()["code"]) == (409, "apartment_has_tenancies")
    codes = {b["code"] for b in client.get("/api/auth/me/deletion/").json()["blockers"]}
    assert {"account_has_tenancy", "account_owns_apartments"} <= codes
