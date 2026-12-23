"""Stage 13: the bills of a family (costs, no shares) and of flatmates with a manager."""

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.access import get_membership
from apps.apartments.models import Apartment, Room, Tenancy
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningTaskAssignment
from apps.cleaning.services import remind as remind_cleaning
from apps.maintenance.models import MaintenanceItem
from apps.maintenance.services import remind as remind_maintenance
from apps.notifications.models import Notification
from apps.notifications.services import Reminders
from apps.reports.report_pdf import content
from apps.reports.services import build
from apps.utilities.models import SharePayment, UtilityParticipantShare
from apps.utilities.services.billing import remind_overdue

JSON = "application/json"
Share = UtilityParticipantShare
TZ = ZoneInfo("Europe/Warsaw")


@pytest.fixture
def home(
    apartment: Apartment,
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> dict[str, User]:
    """One room; Jacek (owner), Ola (manager) and Kamil live there since January."""
    room = Room.objects.create(apartment=apartment, name="Dom", cost_weight=Decimal(1))
    ola, kamil = make_user("ola@example.com", "Ola"), make_user("kamil@example.com", "Kamil")
    make_tenancy(owner, room)
    stay = make_tenancy(ola, room)
    Tenancy.objects.filter(pk=stay.pk).update(manages=["BILLING", "EXPENSES", "CLEANING"])
    make_tenancy(kamil, room)
    return {"jacek": owner, "ola": ola, "kamil": kamil}


def set_kind(apartment: Apartment, kind: str) -> None:
    apartment.kind = kind
    apartment.save()


def bill(client: Client, apartment: Apartment, month: int = 6, **fields: Any) -> dict[str, Any]:
    """A month with a 90.00 flat gross cost and 10.00 a person, not published yet."""
    base = f"/api/apartments/{apartment.pk}"
    services = client.get(f"{base}/utilities/").json()
    if not services:
        made = client.post(f"{base}/utilities/", {"code": "CUSTOM", "name": "Śmieci"}, JSON).json()
        tariff = {
            "utility_service_id": made["id"],
            "name": "Taryfa",
            "valid_from": "2026-01-01",
            "vat_rate": "0",
            "split_method": "PER_PERSON",
            "components": [
                {"name": "Stała", "component_type": "FIXED_MONTHLY_FLAT", "unit_price_net": "90"},
                {"name": "Osoba", "component_type": "PER_PERSON", "unit_price_net": "10"},
            ],
        }
        assert client.post(f"{base}/tariffs/", tariff, JSON).status_code == 201
    body = {"year": 2026, "month": month, "with_entries": True} | fields
    made = client.post(f"{base}/billing-periods/", body, JSON)
    assert made.status_code == 201, made.json()
    return dict(made.json())


def publish(client: Client, apartment: Apartment, period: dict[str, Any]) -> dict[str, Any]:
    url = f"/api/apartments/{apartment.pk}/billing-periods/{period['id']}/publish/"
    response = client.post(url, {}, JSON)
    assert response.status_code == 200, response.json()
    return dict(response.json())


def test_a_family_month_has_costs_and_nothing_to_pay(
    apartment: Apartment,
    home: dict[str, User],
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    set_kind(apartment, "FAMILY")
    Room.objects.update(cost_weight=Decimal("0.5"))  # hidden here, so it cannot stop anything
    ola, kamil = api(home["ola"]), api(home["kamil"])
    draft = bill(ola, apartment, include_rent=True)
    assert draft["include_rent"] is False
    assert kamil.get(f"/api/apartments/{apartment.pk}/billing-periods/").json() == []
    done = publish(ola, apartment, draft)
    assert (done["status"], done["due_date"], done["shares"]) == ("PUBLISHED", None, [])
    assert done["total_gross"] == "120.00"  # 90 + 3 people x 10
    assert not Share.objects.exists()
    assert mail.outbox == []

    # Everybody at home sees the month, its report and the dashboard without payments
    seen = kamil.get(f"/api/apartments/{apartment.pk}/billing-periods/{done['id']}/").json()
    assert (seen["total_gross"], seen["other_shares"]) == ("120.00", [])
    board = kamil.get(f"/api/apartments/{apartment.pk}/dashboard/").json()
    assert set(board["payments"].values()) == {None}
    assert board["utilities"]["latest"]["cost"] == "120.00"
    assert kamil.get("/api/apartments/overview/").json()[0]["amount"] is None
    report = build(get_membership(home["kamil"], apartment.pk), home["kamil"], 2026, 6, "all")
    page = content(report, "pl", date(2026, 7, 1))
    headings = [table.heading for part in page.parts for table in part.tables]
    assert headings == ["Okresy rozliczeń", "Koszty mediów mieszkania"]
    assert "Termin" not in str(page.parts[0].tables[0].rows)
    pdf = kamil.get(f"/api/apartments/{apartment.pk}/reports/pdf/?year=2026&month=6")
    assert pdf.content.startswith(b"%PDF")

    run = Reminders()
    remind_overdue(datetime(2027, 1, 1, 9, tzinfo=TZ), run)
    assert (run.sent, run.failed) == (0, 0)


def test_a_family_month_billed_after_a_change_is_not_a_correction(
    apartment: Apartment, home: dict[str, User], api: Callable[[User], Client]
) -> None:
    set_kind(apartment, "FAMILY")
    jacek = api(home["jacek"])
    period = publish(jacek, apartment, bill(jacek, apartment))
    set_kind(apartment, "SHARED")
    jacek.post(f"/api/apartments/{apartment.pk}/billing-periods/{period['id']}/reopen/")
    first = publish(jacek, apartment, period)
    assert len(first["shares"]) == 3
    events = Notification.objects.values_list("event_type", flat=True)
    assert set(events) == {"BILL_PUBLISHED"}


def test_a_family_month_without_anybody_still_counts(
    apartment: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    """Bills from before the first stay: a cost needs nobody to pay it."""
    set_kind(apartment, "FAMILY")
    client = api(owner)
    assert publish(client, apartment, bill(client, apartment))["total_gross"] == "90.00"


def test_old_shares_go_from_a_reopened_family_month_unless_paid(
    apartment: Apartment, home: dict[str, User], api: Callable[[User], Client]
) -> None:
    set_kind(apartment, "SHARED")
    jacek = api(home["jacek"])
    period = publish(jacek, apartment, bill(jacek, apartment))
    assert len(period["shares"]) == 3
    for share in period["shares"]:
        body = {"amount": share["grand_total"], "paid_at": "2026-07-05"}
        jacek.post(f"/api/shares/{share['id']}/payments/", body, JSON)
    unpaid = Share.objects.get(tenancy__user=home["kamil"])
    unpaid.payments.all().delete()  # e.g. a zero share: PAID without a payment
    url = f"/api/apartments/{apartment.pk}/"
    assert jacek.patch(url, {"kind": "FAMILY"}, JSON).status_code == 200
    detail = f"{url}billing-periods/{period['id']}/"
    assert jacek.get(detail).json()["shares"] == []  # hidden, not deleted
    assert Share.objects.count() == 3
    jacek.post(f"{detail}reopen/")
    publish(jacek, apartment, period)
    assert set(Share.objects.values_list("tenancy__user__display_name", flat=True)) == {
        "Jacek",
        "Ola",
    }


def test_a_manager_of_flatmates_runs_the_bills(
    apartment: Apartment,
    home: dict[str, User],
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    set_kind(apartment, "SHARED")
    ola, kamil = api(home["ola"]), api(home["kamil"])
    period = publish(ola, apartment, bill(ola, apartment))
    # Told: everybody but the author, so the owner too
    assert {m.to[0] for m in mail.outbox} == {"jacek@example.com", "kamil@example.com"}
    assert len(period["shares"]) == 3
    seen = kamil.get(f"/api/apartments/{apartment.pk}/billing-periods/{period['id']}/").json()
    assert [s["display_name"] for s in seen["shares"]] == ["Kamil"]

    share = next(s for s in period["shares"] if s["display_name"] == "Kamil")
    url = f"/api/shares/{share['id']}/"
    pay = {"amount": "10.00", "paid_at": "2026-07-05"}
    stranger = api(make_user("obcy@example.com"))
    for client, status in ((kamil, 403), (stranger, 404)):
        assert client.patch(url, {"transfer_title": "X"}, JSON).status_code == status
        assert client.post(f"{url}payments/", pay, JSON).status_code == status
    paid = ola.post(f"{url}payments/", pay, JSON)
    assert paid.status_code == 201
    payment = f"/api/payments/{paid.json()['id']}/"
    assert kamil.delete(payment).status_code == 403
    assert stranger.delete(payment).status_code == 404

    # What is left to collect goes to the owner: his own share is not in it, for Ola neither hers
    left = Decimal(share["grand_total"]) - 10
    board = ola.get(f"/api/apartments/{apartment.pk}/dashboard/").json()["payments"]
    assert Decimal(board["to_collect"]) == left
    assert (board["paid_count"], board["share_count"]) == (0, 1)
    assert Decimal(board["own_due"]) == Decimal("40.00")
    assert ola.delete(payment).status_code == 204

    # Opt-outs are a part of the bills too
    service = ola.get(f"/api/apartments/{apartment.pk}/utilities/").json()[0]
    ola.patch(
        f"/api/apartments/{apartment.pk}/utilities/{service['id']}/", {"allow_opt_out": True}, JSON
    )
    stay = Tenancy.objects.get(user=home["kamil"])
    out = {"utility_service_id": service["id"], "valid_from": "2026-08-01"}
    exclusions = f"/api/tenancies/{stay.pk}/exclusions/"
    assert kamil.post(exclusions, out, JSON).json()["code"] == "manager_required"
    assert ola.post(exclusions, out, JSON).status_code == 201

    # The home becomes a family: the old shares of the others are out of the manager's sight
    set_kind(apartment, "FAMILY")
    assert ola.get(url).json()["code"] == "not_found"
    assert ola.patch(url, {"transfer_title": "X"}, JSON).json()["code"] == "manager_required"
    assert api(home["jacek"]).get(url).status_code == 200
    old = SharePayment.objects.create(
        share_id=share["id"], amount=Decimal(5), paid_at=date(2026, 7, 6), recorded_by=home["jacek"]
    )
    assert ola.delete(f"/api/payments/{old.pk}/").json()["code"] == "manager_required"
    assert api(home["jacek"]).delete(f"/api/payments/{old.pk}/").status_code == 204

    # In a rental the same person loses all that at once
    set_kind(apartment, "RENTAL")
    assert ola.patch(url, {"transfer_title": "X"}, JSON).json()["code"] == "manager_required"
    assert ola.post(exclusions, out, JSON).json()["code"] == "manager_required"


def test_a_part_switched_off_sends_no_reminders(
    apartment: Apartment, home: dict[str, User], api: Callable[[User], Client]
) -> None:
    set_kind(apartment, "SHARED")
    jacek = api(home["jacek"])
    publish(jacek, apartment, bill(jacek, apartment))
    sunday = datetime(2026, 12, 20, 18, 5, tzinfo=TZ)
    slot = CleaningScheduleSlot.objects.create(
        apartment=apartment,
        week_start=date(2026, 12, 21),
        week_end=date(2026, 12, 27),
        iso_year=2026,
        iso_week=52,
    )
    this = CleaningScheduleSlot.objects.create(
        apartment=apartment,
        week_start=date(2026, 12, 14),
        week_end=date(2026, 12, 20),
        iso_year=2026,
        iso_week=51,
    )
    duty = CleaningDutyType.objects.create(apartment=apartment, name="Kuchnia")
    for week, day in ((slot, None), (this, date(2026, 12, 20))):
        task = CleaningTaskAssignment.objects.create(
            schedule_slot=week, duty_type=duty, assigned_date=day
        )
        task.assigned_users.set([home["kamil"]])
    MaintenanceItem.objects.create(
        apartment=apartment, name="Filtr", last_done_date=date(2026, 1, 1), interval_days=90
    )
    # A past due date for everybody
    Share.objects.update(due_date=date(2026, 7, 1), payment_status="UNPAID")
    Notification.objects.all().delete()
    Share.objects.filter(tenancy__user=home["jacek"]).update(payment_status="PAID")

    def sent() -> list[int]:
        counts = []
        for remind in (remind_overdue, remind_cleaning, remind_maintenance):
            run = Reminders()
            remind(sunday, run)
            assert run.failed == 0
            counts.append(run.sent)
        return counts

    Apartment.objects.update(modules=["EXPENSES"])
    assert sent() == [0, 0, 0]
    Apartment.objects.update(modules=["BILLING", "CLEANING", "MAINTENANCE"])
    assert sent() == [2, 2, 3]


def test_the_calendar_of_a_manager(
    apartment: Apartment, home: dict[str, User], api: Callable[[User], Client]
) -> None:
    """The actor is the person who did it: the owner hears about a manager's change."""
    set_kind(apartment, "FAMILY")
    ola = api(home["ola"])
    base = f"/api/apartments/{apartment.pk}"
    duty = ola.post(f"{base}/cleaning-duties/", {"name": "Kuchnia"}, JSON).json()
    monday = timezone.localdate()
    monday = date.fromordinal(monday.toordinal() - monday.weekday())
    slot = ola.post(f"{base}/cleaning-slots/", {"week_start": str(monday)}, JSON).json()
    body = {"duty_type_id": duty["id"], "user_ids": [home["kamil"].pk]}
    task = ola.post(f"{base}/cleaning-slots/{slot['id']}/assignments/", body, JSON).json()
    told = Notification.objects.filter(event_type="ACTIVITY")
    assert set(told.values_list("recipient__display_name", flat=True)) == {"Jacek", "Kamil"}
    assert all(n.title.startswith("Ola: ") for n in told)

    # Ticking off for somebody, handing his duty over, seeing every swap
    status = f"/api/cleaning-assignments/{task['id']}/status/"
    assert ola.patch(status, {"status": "DONE"}, JSON).status_code == 200
    ola.patch(status, {"status": "PENDING"}, JSON)
    swap = {
        "source_assignment_id": task["id"],
        "from_user_id": home["kamil"].pk,
        "target_user_id": home["jacek"].pk,
    }
    assert ola.post("/api/cleaning-swaps/", swap, JSON).status_code == 201
    assert len(ola.get("/api/cleaning-swaps/").json()) == 1

    # Purchases of the others, and adjustments
    spent = {"expense_date": str(timezone.localdate()), "amount": "20.00", "description": "Chleb"}
    bought = ola.post(f"{base}/expenses/", spent | {"paid_by_id": home["kamil"].pk}, JSON).json()
    assert bought["paid_by_id"] == home["kamil"].pk
    adjust = spent | {"entry_type": "ADJUSTMENT", "amount": "-5.00"}
    assert ola.post(f"{base}/expenses/", adjust, JSON).status_code == 201
    kamil = api(home["kamil"])
    assert kamil.post(f"{base}/expenses/", adjust, JSON).json()["code"] == "manager_required"
    assert kamil.patch(status, {"status": "DONE"}, JSON).status_code == 403
