"""``send_reminders``: each reminder once per its window, whatever the timer frequency."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal as D
from io import StringIO
from typing import Any

import pytest
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningTaskAssignment
from apps.cleaning.services import set_week_start
from apps.maintenance.models import MaintenanceItem
from apps.maintenance.services import mark_done
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.utilities.models import BillingPeriod, UtilityParticipantShare


def run(at: str) -> str:
    out = StringIO()
    call_command("send_reminders", now=at, stdout=out)
    return out.getvalue()


def events(user: User, event: str) -> int:
    return Notification.objects.filter(recipient=user, event_type=event).count()


def test_overdue_payment_on_the_day_after_and_then_weekly(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> None:
    kamil = make_user("kamil@example.com", "Kamil")
    tenancy = make_tenancy(kamil, rooms[1])
    period = BillingPeriod.objects.create(
        apartment=apartment,
        year=2026,
        month=1,
        date_from=date(2026, 1, 1),
        date_to=date(2026, 1, 31),
        days_in_month=31,
        label="01/2026",
        status=BillingPeriod.Status.PUBLISHED,
        due_date=date(2026, 2, 9),
    )
    share = UtilityParticipantShare.objects.create(
        billing_period=period,
        tenancy=tenancy,
        days_present=31,
        room_weight_snapshot=D("0.2971"),
        effective_weight_snapshot=D(1),
        media_total=D("100.00"),
        grand_total=D("100.00"),
        remaining_amount=D("60.00"),
        amount_paid=D("40.00"),
        payment_status="PARTIAL",
        due_date=date(2026, 2, 9),
    )
    assert "payments 0" in run("2026-02-09T20:00")  # not late on the due date
    assert "payments 1" in run("2026-02-10T08:00")
    assert "payments 0" in run("2026-02-10T08:30")
    assert "payments 0" in run("2026-02-16T08:00")
    assert "payments 1" in run("2026-02-17T08:00")
    notice = Notification.objects.filter(recipient=kamil, event_type="PAYMENT_OVERDUE").first()
    assert notice is not None and notice.email_sent and "60,00 zł" in notice.body
    UtilityParticipantShare.objects.filter(pk=share.pk).update(
        payment_status="PAID", remaining_amount=0
    )
    assert "payments 0" in run("2026-02-24T08:00")


def test_cleaning_plan_on_sunday_evening_and_day_duties_in_the_morning(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> None:
    ola = make_user("ola@example.com", "Ola", language="en")
    make_tenancy(owner, rooms[0])
    make_tenancy(ola, rooms[1])
    duty = CleaningDutyType.objects.create(apartment=apartment, name="Kuchnia")
    slot = CleaningScheduleSlot.objects.create(
        apartment=apartment,
        week_start=date(2026, 6, 8),
        week_end=date(2026, 6, 14),
        iso_year=2026,
        iso_week=24,
    )
    week = CleaningTaskAssignment.objects.create(schedule_slot=slot, duty_type=duty)
    week.assigned_users.add(ola)
    day = CleaningTaskAssignment.objects.create(
        schedule_slot=slot, duty_type=duty, assigned_date=date(2026, 6, 10)
    )
    day.assigned_users.add(owner, ola)

    assert "cleaning 0" in run("2026-06-07T17:59")
    assert "cleaning 2" in run("2026-06-07T18:05")  # one plan per person
    assert "cleaning 0" in run("2026-06-07T18:35")
    plan = Notification.objects.get(recipient=ola, event_type="CLEANING_WEEK")
    assert plan.title == "Cleaning 08.06\N{EN DASH}14.06.2026"
    assert "Kuchnia, Kuchnia (10.06)" in plan.body
    assert "cleaning 0" in run("2026-06-10T07:30")
    assert "cleaning 2" in run("2026-06-10T08:00")
    assert "cleaning 0" in run("2026-06-10T12:00")

    # A week from Saturday: the plan comes on Friday evening
    CleaningScheduleSlot.objects.create(
        apartment=apartment,
        week_start=date(2026, 6, 20),
        week_end=date(2026, 6, 26),
        iso_year=2026,
        iso_week=26,
    ).assignments.create(duty_type=duty).assigned_users.add(ola)
    assert "cleaning 0" in run("2026-06-18T18:05")
    assert "cleaning 1" in run("2026-06-19T18:05")
    assert events(owner, "CLEANING_DAY") == 1


def test_a_week_that_moved_gets_its_plan_again_but_only_for_who_lives_here_then(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> None:
    ola, jan = make_user("ola@example.com", "Ola"), make_user("jan@example.com", "Jan")
    make_tenancy(ola, rooms[0])
    make_tenancy(jan, rooms[1], end=date(2026, 6, 9))
    duty = CleaningDutyType.objects.create(apartment=apartment, name="Kuchnia")
    slot = CleaningScheduleSlot.objects.create(
        apartment=apartment,
        week_start=date(2026, 6, 8),
        week_end=date(2026, 6, 14),
        iso_year=2026,
        iso_week=24,
    )
    CleaningTaskAssignment.objects.create(schedule_slot=slot, duty_type=duty).assigned_users.set(
        [ola, jan]
    )
    assert "cleaning 2" in run("2026-06-07T18:05")
    set_week_start(apartment, 3, owner)  # Thursday 11.06 - 17.06, after the stay of Jan
    assert "cleaning 1" in run("2026-06-10T18:05")
    assert "cleaning 0" in run("2026-06-10T18:35")
    plans = Notification.objects.filter(event_type="CLEANING_WEEK", recipient=ola)
    assert plans.count() == 2
    assert "11.06" in (newest := plans.order_by("-created_at")[0]).title + newest.body


def test_maintenance_alert_from_a_week_before_at_most_every_two_weeks(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> None:
    kamil = make_user("kamil@example.com")
    make_tenancy(kamil, rooms[1])
    item = MaintenanceItem.objects.create(
        apartment=apartment,
        name="Filtr wody",
        last_done_date=date(2026, 7, 7),
        interval_days=90,
        notify_email_enabled=False,
    )  # due 5.10
    assert "maintenance 0" in run("2026-09-27T09:00")
    assert "maintenance 2" in run("2026-09-28T09:00")  # owner + resident
    assert "maintenance 0" in run("2026-10-11T09:00")
    assert "maintenance 2" in run("2026-10-12T09:00")  # overdue, 14 days later
    overdue = Notification.objects.filter(recipient=kamil, event_type="MAINTENANCE_DUE").first()
    assert (
        overdue is not None
        and overdue.title == "Po terminie: Filtr wody"
        and not overdue.email_sent
    )
    mark_done(item, date(2026, 10, 13), date(2026, 10, 13), kamil)
    assert "maintenance 0" in run("2026-10-14T09:00")
    assert mail.outbox == []


def test_a_failing_reminder_does_not_stop_the_others(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_tenancy: Callable[..., Tenancy],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_tenancy(owner, rooms[0])
    for name in ("Filtr", "Piec"):
        MaintenanceItem.objects.create(
            apartment=apartment, name=name, last_done_date=date(2026, 1, 1), interval_days=30
        )

    def broken_for_the_filter(
        recipient: User, event: str, context: dict[str, Any], **kwargs: Any
    ) -> Notification:
        if context["item"] == "Filtr":
            raise RuntimeError("template missing")
        return notify(recipient, event, context, **kwargs)

    monkeypatch.setattr("apps.maintenance.services.notify", broken_for_the_filter)
    with pytest.raises(CommandError, match="1 reminder"):
        run("2026-03-01T09:00")
    assert Notification.objects.filter(event_type="MAINTENANCE_DUE").count() == 1


def test_reminders_wait_for_the_morning(
    apartment: Apartment, rooms: list[Room], owner: User, make_tenancy: Callable[..., Tenancy]
) -> None:
    make_tenancy(owner, rooms[0])
    MaintenanceItem.objects.create(
        apartment=apartment, name="Piec", last_done_date=date(2026, 1, 1), interval_days=30
    )
    assert "maintenance 0" in run("2026-03-01T00:15")
    assert "maintenance 1" in run("2026-03-01T08:00")
