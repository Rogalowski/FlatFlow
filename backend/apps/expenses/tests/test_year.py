"""The timer in January: a reminder about missing purchases, then the year closes by itself."""

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal as D
from io import StringIO

import pytest
from django.core import mail
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.models import Apartment, ApartmentKind, Room, Tenancy
from apps.audit.models import AuditEntry
from apps.expenses import services
from apps.expenses.models import SharedExpense
from apps.notifications.models import Category, Notification, NotificationSettings

ROLLOVER = SharedExpense.EntryType.YEAR_ROLLOVER


def run(at: str) -> str:
    out = StringIO()
    call_command("send_reminders", now=at, stdout=out)
    return out.getvalue().strip().rsplit(", ", 1)[1]  # "purchases N"


def buy(
    apartment: Apartment,
    who: User,
    amount: str,
    day: date = date(2026, 3, 1),
    written: date | None = None,
) -> None:
    """``written``: the day it was added in the app (default: the day of the purchase)."""
    expense = SharedExpense.objects.create(
        apartment=apartment,
        paid_by=who,
        created_by=who,
        expense_date=day,
        billing_year=day.year,
        amount=D(amount),
    )
    noon = timezone.make_aware(datetime.combine(written or day, datetime.min.time()))
    SharedExpense.objects.filter(pk=expense.pk).update(created_at=noon)


def carried(apartment: Apartment) -> list[tuple[str, D, int]]:
    entries = apartment.shared_expenses.filter(entry_type=ROLLOVER).select_related("paid_by")
    return [(e.paid_by.display_name, e.amount, e.billing_year) for e in entries]


@pytest.fixture
def kamil(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> User:
    kamil = make_user("kamil@example.com", "Kamil")
    make_tenancy(owner, rooms[0])
    make_tenancy(kamil, rooms[1])
    buy(apartment, owner, "150.00")
    buy(apartment, kamil, "120.00")
    return kamil


def test_a_reminder_on_new_years_day_and_the_year_closes_after_five_days(
    apartment: Apartment, owner: User, kamil: User, api: Callable[[User], Client]
) -> None:
    assert run("2026-12-31T23:45") == "purchases 0"
    assert run("2027-01-01T07:45") == "purchases 0"
    assert run("2027-01-01T08:00") == "purchases 2"
    assert run("2027-01-01T08:15") == run("2027-01-05T23:45") == "purchases 0"
    asked = Notification.objects.get(recipient=kamil)
    assert asked.title == "Dopisz zakupy z 2026: Na Krzywka"
    assert "dopisz go do 5 stycznia" in asked.body
    assert asked.action_url == f"/apartments/{apartment.pk}/expenses"
    assert {m.to[0] for m in mail.outbox} == {owner.email, kamil.email}
    assert carried(apartment) == []

    # Added in the new year for the old one, and a purchase of the new one: both count
    buy(apartment, kamil, "10.00", date(2026, 12, 30))
    buy(apartment, kamil, "5.00", date(2027, 1, 3))
    mail.outbox.clear()
    assert run("2027-01-06T07:45") == "purchases 0"
    assert run("2027-01-06T08:00") == "purchases 2"
    assert carried(apartment) == [("Jacek", D("20.00"), 2027)]
    new_year = services.summary(apartment, 2027, date(2027, 1, 6))
    assert [r["total"] for r in new_year["residents"]] == [D("20.00"), D("5.00")]
    assert new_year["next_user_id"] == kamil.pk
    told = Notification.objects.filter(recipient=kamil).first()
    assert told and told.title == "Zakupy z 2026 zamknięte: Na Krzywka"
    assert mail.outbox == []  # nobody has to do anything any more

    # The log says who did it: the app, not the owner
    log = api(kamil).get(f"/api/apartments/{apartment.pk}/audit/").json()["results"]
    assert (log[0]["actor_id"], log[0]["actor_name"]) == (None, "Mieszkownik")
    summary = f"/api/apartments/{apartment.pk}/expenses/summary/"
    years = [api(kamil).get(f"{summary}?year={y}").json()["closed"] for y in (2026, 2027)]
    assert years == [True, False]
    assert run("2027-01-06T08:15") == run("2027-01-31T12:00") == "purchases 0"
    # And a year later again
    assert run("2028-01-01T08:00") == "purchases 2"


def test_what_somebody_removes_does_not_come_back(apartment: Apartment, kamil: User) -> None:
    run("2027-01-06T08:00")
    apartment.shared_expenses.filter(entry_type=ROLLOVER).delete()
    run("2027-01-06T08:15")
    assert carried(apartment) == []


def test_equal_sums_close_the_year_too(apartment: Apartment, owner: User, kamil: User) -> None:
    buy(apartment, kamil, "30.00")
    assert run("2027-01-06T08:00") == "purchases 0"
    buy(apartment, owner, "40.00", date(2026, 12, 30))  # too late, as the reminder said
    assert run("2027-01-06T08:15") == "purchases 0"
    assert carried(apartment) == []


def test_a_year_closed_by_hand_is_left_alone(
    apartment: Apartment, owner: User, kamil: User
) -> None:
    services.rollover_year(apartment, owner, 2026, date(2027, 1, 1))
    before = Notification.objects.count()
    assert run("2027-01-01T08:00") == run("2027-01-06T08:00") == "purchases 0"
    assert Notification.objects.count() == before
    assert carried(apartment) == [("Jacek", D("30.00"), 2027)]
    assert AuditEntry.objects.get().actor == owner


def test_a_year_opened_again_by_hand_before_the_day_is_closed_as_promised(
    apartment: Apartment, owner: User, kamil: User
) -> None:
    """Closed too early: the carried entries removed to add a purchase, or equal sums at first."""
    services.rollover_year(apartment, owner, 2026, date(2027, 1, 1))
    apartment.shared_expenses.filter(entry_type=ROLLOVER).delete()
    buy(apartment, kamil, "30.00", date(2026, 12, 30))
    assert services.rollover_year(apartment, owner, 2026, date(2027, 1, 2)) == []  # equal
    buy(apartment, kamil, "8.00", date(2026, 12, 31), written=date(2027, 1, 4))
    assert run("2027-01-06T08:00") == "purchases 2"
    assert carried(apartment) == [("Kamil", D("8.00"), 2027)]


def test_a_year_copied_in_after_the_day_is_closed_by_hand(
    apartment: Apartment, owner: User, kamil: User
) -> None:
    """Else the first entry copied would move alone, minutes before the others."""
    late = date(2027, 1, 10)
    SharedExpense.objects.all().delete()
    buy(apartment, owner, "800.00", written=late)
    assert run("2027-01-10T12:00") == "purchases 0"
    buy(apartment, kamil, "790.00", written=late)
    assert run("2027-01-10T12:15") == "purchases 0"
    services.rollover_year(apartment, owner, 2026, late)
    assert carried(apartment) == [("Jacek", D("10.00"), 2027)]


def test_an_old_year_is_never_closed_later_by_itself(apartment: Apartment, kamil: User) -> None:
    """The first run after this feature came, or after a long break of the server."""
    assert run("2027-02-01T08:00") == run("2027-12-26T12:00") == "purchases 0"
    assert carried(apartment) == []


def test_no_queue_no_closing(
    apartment: Apartment, kamil: User, make_user: Callable[..., User]
) -> None:
    def quiet() -> bool:
        return run("2027-01-01T08:00") == run("2027-01-06T08:00") == "purchases 0"

    Apartment.objects.update(kind=ApartmentKind.FAMILY)
    assert quiet()
    Apartment.objects.update(kind=ApartmentKind.SHARED, modules=["BILLING"])
    assert quiet()
    Apartment.objects.update(modules=["EXPENSES"])
    Tenancy.objects.filter(user=kamil).update(end_date=date(2026, 11, 30))  # one person is left
    assert quiet()
    Tenancy.objects.filter(user=kamil).update(end_date=None)
    everything = list(SharedExpense.objects.all())
    SharedExpense.objects.all().delete()
    assert quiet()
    SharedExpense.objects.bulk_create(everything)
    assert not quiet()


def test_who_is_told(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    kamil: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> None:
    """Neither somebody cut off, nor a person who has not joined, nor a newcomer of January; who
    switched the mails about purchases off sees the reminder in the app only."""
    gone, waiting = make_user("ola@example.com", "Ola"), make_user("jan@example.com", "Jan")
    stay = make_tenancy(gone, rooms[2])
    Tenancy.objects.filter(pk=stay.pk).update(access_revoked=True)
    make_tenancy(waiting, rooms[2])
    User.objects.filter(pk=waiting.pk).update(has_account=False)
    make_tenancy(make_user("ewa@example.com", "Ewa"), rooms[2], start=date(2027, 1, 1))
    quiet = [c for c in Category.values if c != Category.EXPENSES]
    NotificationSettings.objects.create(user=kamil, email_categories=quiet)
    assert run("2027-01-02T09:00") == "purchases 2"
    told = Notification.objects.values_list("recipient__display_name", flat=True)
    assert set(told) == {"Jacek", "Kamil"}
    assert [m.to for m in mail.outbox] == [[owner.email]]
