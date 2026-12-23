"""The dashboard and the apartment list (R10, R11 of stage 8): the owner's and the residents'
numbers, nothing of the others beyond what they may see, a constant number of queries."""

from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal as D
from types import SimpleNamespace
from typing import Any

import pytest
from django.db import connection
from django.db.models import Sum
from django.test import Client
from django.test.utils import CaptureQueriesContext

from apps.accounts.models import User
from apps.apartments.access import get_membership
from apps.apartments.models import Apartment, Room, Tenancy
from apps.audit.models import AuditEntry
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningTaskAssignment
from apps.expenses.models import SharedExpense
from apps.maintenance.models import MaintenanceItem
from apps.reports import dashboard
from apps.utilities.models import UtilityParticipantShare
from apps.utilities.tests.test_billing import add_entry, media, new_period, publish

__all__ = ["media"]
TODAY = date(2026, 12, 22)  # a Tuesday
MONDAY = date(2026, 12, 21)
Share = UtilityParticipantShare


def week(apartment: Apartment, monday: date, skipped: bool = False) -> CleaningScheduleSlot:
    iso = monday.isocalendar()
    return CleaningScheduleSlot.objects.create(
        apartment=apartment,
        week_start=monday,
        week_end=monday + timedelta(days=6),
        iso_year=iso.year,
        iso_week=iso.week,
        is_skipped=skipped,
    )


def duty(
    slot: CleaningScheduleSlot, kind: CleaningDutyType, people: list[User], status: str = "PENDING"
) -> CleaningTaskAssignment:
    assignment = CleaningTaskAssignment.objects.create(
        schedule_slot=slot, duty_type=kind, status=status
    )
    assignment.assigned_users.set(people)
    return assignment


@pytest.fixture
def house(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> dict[str, Any]:
    """Jacek (owner, resident), Kamil and Ola. Published: August (Internet, rents), September
    (Internet), October (Internet and trash); November: a draft. Purchases, a cleaning week
    with two duties, a skipped week, maintenance items and change-log entries."""
    kamil = make_user("kamil@example.com", "Kamil")
    ola = make_user("ola@example.com", "Ola")
    make_tenancy(owner, rooms[0])
    for person, room, rent in ((kamil, rooms[1], "1000.00"), (ola, rooms[2], "900.00")):
        stay = make_tenancy(person, room)
        Tenancy.objects.filter(pk=stay.pk).update(monthly_rent=D(rent))
    jacek = api(owner)
    for month, services in (
        (8, [media.internet]),
        (9, [media.internet]),
        (10, [media.internet, media.trash]),
    ):
        period = new_period(jacek, apartment, month=month, include_rent=month == 8)
        for service in services:
            add_entry(jacek, apartment, period, utility_service_id=service.pk)
        publish(jacek, apartment, period)
    new_period(jacek, apartment, month=11)
    august = Share.objects.filter(billing_period__month=8)
    august.filter(tenancy__user=ola).update(due_date=date(2026, 9, 9))  # overdue
    august.filter(tenancy__user=owner).update(payment_status="PAID", remaining_amount=D(0))

    def bought(who: User, day: date, amount: str, kind: str = "PURCHASE") -> None:
        SharedExpense.objects.create(
            apartment=apartment,
            paid_by=who,
            created_by=who,
            expense_date=day,
            billing_year=day.year,
            amount=D(amount),
            entry_type=kind,
        )

    bought(kamil, date(2026, 12, 3), "40.00")
    bought(ola, date(2026, 11, 20), "100.00")
    bought(owner, date(2026, 12, 10), "-5.00", "ADJUSTMENT")

    bathroom = CleaningDutyType.objects.create(apartment=apartment, name="Łazienka")
    kitchen = CleaningDutyType.objects.create(apartment=apartment, name="Kuchnia")
    now = week(apartment, MONDAY)
    duty(now, bathroom, [kamil], "DONE")
    duty(now, kitchen, [owner])
    week(apartment, MONDAY + timedelta(weeks=1), skipped=True)
    past = week(apartment, MONDAY - timedelta(weeks=2))
    duty(past, kitchen, [ola])  # never ticked: not "her turn" any more

    for name, done, interval in (
        ("Filtr", date(2026, 12, 1), 30),
        ("Kocioł", date(2026, 1, 15), 365),
        ("Okap", date(2026, 10, 1), 60),
        ("Czujnik", date(2026, 12, 20), 365),
        ("Notatka", None, None),
    ):
        MaintenanceItem.objects.create(
            apartment=apartment, name=name, last_done_date=done, interval_days=interval
        )
    for i in range(6):
        AuditEntry.objects.create(
            apartment=apartment,
            actor=kamil,
            module="EXPENSES",
            action="CREATED",
            object_type="expenses.sharedexpense",
            object_id=i,
            object_label=f"Zakup {i}",
            changes={},
        )
    return {"jacek": owner, "kamil": kamil, "ola": ola, "kitchen": kitchen}


def board(apartment: Apartment, user: User, today: date = TODAY) -> dict[str, Any]:
    return dashboard.dashboard(get_membership(user, apartment.pk), user, today)


def remaining(**filters: Any) -> D:
    return Share.objects.filter(**filters).aggregate(t=Sum("remaining_amount"))["t"] or D(0)


def test_the_owner_sees_the_months_what_to_collect_and_the_plan(
    apartment: Apartment, house: dict[str, Any]
) -> None:
    jacek = house["jacek"]
    data = board(apartment, jacek)
    media_tile = data["utilities"]
    assert (media_tile["latest"]["year"], media_tile["latest"]["month"]) == (2026, 10)
    october, september = media_tile["latest"]["cost"], media_tile["series"][-2]["cost"]
    assert september == D("60.00")
    assert media_tile["change_percent"] == ((october - september) / september * 100).quantize(
        D("0.1")
    )
    assert [(p["month"], p["cost"]) for p in media_tile["series"]] == [
        (5, None),
        (6, None),
        (7, None),
        (8, D("60.00")),
        (9, D("60.00")),
        (10, october),
    ]
    assert media_tile["draft"]["label"] == "11/2026"

    pay = data["payments"]
    assert pay["to_collect"] == remaining(tenancy__user__in=[house["kamil"], house["ola"]])
    assert (pay["paid_count"], pay["share_count"]) == (0, 2)  # Kamil and Ola: not his own
    # August of Ola is the oldest; six shares of two people, without his own
    assert (pay["open_count"], len(pay["open"])) == (6, 4)
    first = pay["open"][0]
    assert (first["display_name"], first["label"], first["remaining_amount"]) == (
        "Ola",
        "08/2026",
        D("920.00"),
    )
    assert {row["display_name"] for row in pay["open"]} == {"Kamil", "Ola"}
    assert pay["own_due"] == remaining(tenancy__user=jacek)  # he lives here too
    assert pay["own_next"]["label"] == "09/2026"  # August is paid

    shopping = data["expenses"]
    assert (shopping["year_spent"], shopping["month_spent"]) == (D("140.00"), D("40.00"))
    buyer = shopping["next_user"]
    assert (buyer["display_name"], buyer["total"]) == ("Jacek", D("-5.00"))

    cleaning = data["cleaning"]
    this_week = cleaning["week"]
    assert (this_week.week_start, this_week.planned, this_week.is_skipped) == (MONDAY, True, False)
    assert (cleaning["unplanned_weeks"], cleaning["current_done"], cleaning["current_total"]) == (
        2,
        1,
        2,
    )
    assert cleaning["my_next"].duty_type == house["kitchen"]
    assert cleaning["has_duties"] is True

    assert [i.name for i in data["maintenance"]] == ["Okap", "Filtr", "Kocioł"]
    assert [e.object_label for e in data["activity"]] == [f"Zakup {i}" for i in (5, 4, 3, 2, 1)]
    apartment.modules = ["BILLING", "MAINTENANCE"]
    apartment.save()
    assert board(apartment, jacek)["activity"] == []  # nothing of a part switched off


def test_a_resident_gets_only_his_own_amounts(apartment: Apartment, house: dict[str, Any]) -> None:
    ola = house["ola"]
    pay = board(apartment, ola)["payments"]
    assert pay["own_due"] == remaining(tenancy__user=ola)
    assert pay["own_overdue_count"] == 1
    assert pay["own_next"]["label"] == "08/2026"
    assert {pay[k] for k in ("to_collect", "paid_count", "share_count")} == {None}
    assert (pay["open"], pay["open_count"]) == (None, None)  # not what the others owe
    data = board(apartment, ola)
    assert data["utilities"]["draft"] is None
    assert data["cleaning"]["my_next"] is None  # her duty two weeks ago is over


def test_a_former_resident_still_sees_what_he_owes(
    apartment: Apartment, house: dict[str, Any], api: Callable[[User], Client]
) -> None:
    stay = Tenancy.objects.get(user=house["ola"])
    url = f"/api/apartments/{apartment.pk}/tenancies/{stay.pk}/archive/"
    api(house["jacek"]).post(url, {"end_date": "2026-10-31"}, content_type="application/json")
    pay = board(apartment, house["ola"])["payments"]
    assert pay["own_due"] == remaining(tenancy__user=house["ola"])
    assert pay["to_collect"] is None


def test_january_starts_a_new_year_and_new_weeks(
    apartment: Apartment, house: dict[str, Any]
) -> None:
    data = board(apartment, house["jacek"], date(2027, 1, 5))
    assert data["cleaning"]["week"].week_start == date(2027, 1, 4)
    assert (data["expenses"]["billing_year"], data["expenses"]["year_spent"]) == (2027, D(0))
    assert dashboard._month_before(2027, 1) == (2026, 12)


def count(client: Client, url: str) -> int:
    with CaptureQueriesContext(connection) as queries:
        response = client.get(url)
    assert response.status_code == 200, response.json()
    return len(queries)


def test_the_endpoint_checks_membership_and_keeps_its_queries(
    apartment: Apartment,
    house: dict[str, Any],
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    url = f"/api/apartments/{apartment.pk}/dashboard/"
    jacek = api(house["jacek"])
    body = jacek.get(url).json()
    assert body["payments"]["to_collect"] == str(
        remaining(tenancy__user__in=[house["kamil"], house["ola"]])
    )
    assert body["cleaning"]["week"]["assignments"][0]["duty_name"] == "Łazienka"
    assert body["activity"][0]["actor_name"] == "Kamil"
    resident = api(house["kamil"]).get(url).json()["payments"]
    assert resident["own_due"] == str(remaining(tenancy__user=house["kamil"]))
    owner_only = ("to_collect", "open", "open_count", "paid_count", "share_count")
    assert all(resident[key] is None for key in owner_only)
    assert api(make_user("obcy@example.com")).get(url).status_code == 404
    Tenancy.objects.filter(user=house["ola"]).update(
        status="ARCHIVED", end_date=date(2026, 10, 31), access_revoked=True
    )
    revoked = api(house["ola"]).get(url)
    assert (revoked.status_code, revoked.json()["code"]) == (403, "access_revoked")
    assert api(house["ola"]).get("/api/apartments/overview/").json() == []

    before = count(jacek, url)
    later = week(apartment, MONDAY + timedelta(weeks=2))
    for kind in CleaningDutyType.objects.all():
        duty(later, kind, [house["kamil"], house["ola"]])
    MaintenanceItem.objects.create(
        apartment=apartment, name="Pralka", last_done_date=TODAY, interval_days=90
    )
    assert count(jacek, url) == before <= 27


def test_the_apartment_list_shows_mine_with_their_numbers(
    apartment: Apartment,
    house: dict[str, Any],
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    jacek = api(house["jacek"])
    alone = count(jacek, "/api/apartments/overview/")  # one apartment
    landlord = make_user("wlasciciel@example.com", "Marek")
    loft = Apartment.objects.create(owner=landlord, name="Loft", address="ul. Długa 1")
    room = Room.objects.create(apartment=loft, name="Pokój", cost_weight=D(1))
    Tenancy.objects.create(
        apartment=loft,
        room=room,
        user=house["jacek"],
        role="TENANT",
        start_date=date(2026, 1, 1),
        status="ACTIVE",
    )
    Apartment.objects.create(owner=landlord, name="Obce")  # not his
    assert count(jacek, "/api/apartments/overview/") == alone <= 10  # the same for two
    cards = jacek.get("/api/apartments/overview/").json()
    assert [c["name"] for c in cards] == ["Loft", "Na Krzywka"]
    loft_card, mine = cards
    assert (loft_card["role"], loft_card["is_owner"], loft_card["residents_count"]) == (
        "TENANT",
        False,
        1,
    )
    assert (loft_card["amount"], loft_card["overdue"], loft_card["next_cleaning"]) == (
        "0.00",
        False,
        None,
    )
    assert (mine["role"], mine["residents_count"], mine["overdue"]) == ("OWNER_RESIDENT", 3, True)
    assert mine["amount"] == str(remaining(tenancy__user__in=[house["kamil"], house["ola"]]))
    assert mine["next_cleaning"]["duty_name"] == "Kuchnia"
    assert "bank_account_iban" not in mine

    ola = api(house["ola"]).get("/api/apartments/overview/").json()
    assert [(c["role"], c["overdue"]) for c in ola] == [("TENANT", True)]
