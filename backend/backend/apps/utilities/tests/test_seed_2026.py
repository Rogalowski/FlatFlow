"""Spec test 1: the 2026 sheet regression (January-November, tolerance 0.02 zł)."""

from collections.abc import Callable
from decimal import Decimal as D
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Tenancy
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningTaskAssignment
from apps.expenses.models import SharedExpense
from apps.maintenance.models import MaintenanceItem
from apps.notifications.models import Notification
from apps.utilities.models import BillingPeriod, MeterReading, SharePayment, UtilityEntry
from apps.utilities.services.billing import entry_warnings, period_total

OWNER = "jacek@example.com"
# Spec section 9: month -> utilities total, rooms 1-3 (who and how much)
REFERENCE = {
    1: ("1129.61", ("Jacek", "459.89"), ("Kamil", "348.69"), ("Mikołaj", "321.03")),
    2: ("941.68", ("Jacek", "379.49"), ("Kamil", "291.98"), ("Mikołaj", "270.21")),
    3: ("457.91", ("Jacek", "171.81"), ("Kamil", "146.23"), ("Mikołaj", "139.87")),
    4: ("365.48", ("Jacek", "130.03"), ("Kamil", "119.09"), ("Mikołaj", "116.36")),
    5: ("446.21", ("Jacek", "175.76"), ("Kamil", "139.71"), ("Mikołaj", "130.74")),
    6: ("445.46", ("Jacek", "175.35"), ("Kamil", "139.52"), ("Mikołaj", "130.60")),
    7: ("457.44", ("Jacek", "178.95"), ("Kamil", "143.64"), ("Mikołaj", "134.86")),
    8: ("433.56", ("Jacek", "169.16"), ("Kamil", "136.29"), ("Mikołaj", "128.11")),
    9: ("417.53", ("Jacek", "163.89"), ("Kamil", "130.92"), ("Mikołaj", "122.72")),
    10: ("660.66", ("Jacek", "268.07"), ("Przemek", "204.24"), ("Mikołaj", "188.35")),
    11: ("920.57", ("Jacek", "382.56"), ("Przemek", "281.57"), ("Remik", "256.44")),
}
TOLERANCE = D("0.02")


@pytest.fixture
def seed(db: None) -> Callable[[], str]:
    def run() -> str:
        out = StringIO()
        call_command("seed_2026", owner_email=OWNER, stdout=out)
        return out.getvalue()

    return run


def test_spec1_regression_of_january_to_november(seed: Callable[[], str]) -> None:
    seed()
    periods = list(BillingPeriod.objects.order_by("date_from"))
    assert [p.month for p in periods] == list(range(1, 12))  # no December

    for period in periods:
        total, *rooms = REFERENCE[period.month]
        shares = sorted(
            period.shares.select_related("tenancy__room", "tenancy__user"),
            key=lambda s: s.tenancy.room.sort_order,
        )
        assert abs(period_total(period) - D(total)) <= TOLERANCE, period.label
        assert sum(s.media_total for s in shares) == period_total(period)
        assert [s.tenancy.user.display_name for s in shares] == [name for name, _ in rooms]
        for share, (_, amount) in zip(shares, rooms, strict=True):
            assert abs(share.grand_total - D(amount)) <= TOLERANCE, (period.label, share)
        assert (period.status, period.include_rent) == (BillingPeriod.Status.PUBLISHED, False)
        assert all(s.payment_status == "PAID" for s in shares)


def test_spec1_two_water_meters_and_the_march_april_gap(seed: Callable[[], str]) -> None:
    seed()
    water = UtilityEntry.objects.filter(utility_service__code="WATER")
    assert {e.readings.count() for e in water} == {2}
    january = water.get(billing_period__month=1).readings.order_by("meter__name")
    assert [(r.value_before, r.value_after) for r in january] == [
        (D("461.000"), D("464.000")),
        (D("268.500"), D("271.300")),
    ]
    march = BillingPeriod.objects.get(month=3)
    assert (str(march.reading_date), march.notes) == ("2026-03-27", "liczniki spisane 27.03.2026")
    april_gas = UtilityEntry.objects.get(billing_period__month=4, utility_service__code="GAS")
    assert [(g["expected"], g["actual"]) for g in entry_warnings(april_gas)] == [
        (D("3268.000"), D("3289.900"))
    ]


def test_seed_is_idempotent(seed: Callable[[], str]) -> None:
    seed()
    counts = (
        BillingPeriod.objects.count(),
        MeterReading.objects.count(),
        SharePayment.objects.count(),
    )
    assert "already seeded" in seed()
    assert (
        BillingPeriod.objects.count(),
        MeterReading.objects.count(),
        SharePayment.objects.count(),
    ) == counts


def test_seeded_tenant_sees_only_his_periods_and_share(
    seed: Callable[[], str], api: Callable[[User], Client]
) -> None:
    seed()
    przemek = User.objects.get(display_name="Przemek")
    apartment_id = BillingPeriod.objects.values_list("apartment_id", flat=True).distinct().get()
    client = api(przemek)
    listed = client.get(f"/api/apartments/{apartment_id}/billing-periods/").json()
    assert [p["month"] for p in listed] == [10, 11]
    detail = client.get(f"/api/apartments/{apartment_id}/billing-periods/{listed[0]['id']}/").json()
    assert [s["display_name"] for s in detail["shares"]] == ["Przemek"]


def test_seed_adds_purchases_cleaning_and_maintenance(seed: Callable[[], str]) -> None:
    seed()
    purchases = SharedExpense.objects.order_by("expense_date")
    assert [(str(p.expense_date), p.amount) for p in purchases] == [
        ("2026-01-07", D("31.00")),
        ("2026-01-22", D("16.00")),
        ("2026-02-02", D("9.00")),
        ("2026-03-09", D("50.00")),
    ]
    assert {p.paid_by.display_name for p in purchases} == {"Jacek"}

    slots = CleaningScheduleSlot.objects.order_by("week_start")
    assert [s.iso_week for s in slots] == list(range(1, 49))
    assert str(slots[0].week_start) == "2025-12-29"  # 2026-W01
    assert slots.filter(is_skipped=True).count() == 2  # the sheet's "NIKT"
    duty = CleaningDutyType.objects.get(is_default=True)
    assert duty.name == "Całe mieszkanie"
    assert {d.name for d in CleaningDutyType.objects.filter(is_default=False)} == {
        "Kuchnia",
        "Łazienka",
        "Korytarz",
        "Śmieci",
    }
    on_duty = {
        u
        for a in CleaningTaskAssignment.objects.all()
        for u in a.assigned_users.values_list("display_name", flat=True)
    }
    assert {"Krzysiek", "Janek"} <= on_duty
    historical = User.objects.filter(display_name__in=["Krzysiek", "Janek"])
    assert not Tenancy.objects.filter(user__in=historical).exists()

    items = {i.name: i for i in MaintenanceItem.objects.all()}
    assert (
        items["Filtr wody AQUAPHOR A5 MG"].interval_days,
        str(items["Filtr wody AQUAPHOR A5 MG"].last_done_date),
    ) == (90, "2026-07-07")
    assert items["Piec gazowy Termet Termex Eco"].vendor_info == "Piotr Gajos, tel. 506121510"
    assert len(items) == 4


def test_seed_fills_missing_sections_of_an_existing_apartment(seed: Callable[[], str]) -> None:
    seed()
    SharedExpense.objects.all().delete()
    MaintenanceItem.objects.all().delete()
    out = seed()
    assert "4 purchases" in out and "4 maintenance items" in out and "periods" not in out
    assert BillingPeriod.objects.count() == 11
    assert Notification.objects.count() == 0  # the history is imported silently


def test_seed_without_owner_email_uses_sole_superuser(db: None) -> None:
    with pytest.raises(CommandError, match="--owner-email"):
        call_command("seed_2026")
    User.objects.create_superuser(OWNER, display_name="Jacek")
    out = StringIO()
    call_command("seed_2026", stdout=out)
    assert f"for {OWNER}:" in out.getvalue()
