from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from django.core.management import call_command

from apps.accounts.models import User
from apps.apartments.models import Apartment, Tenancy
from apps.cleaning.models import CleaningScheduleSlot, CleaningTaskAssignment
from apps.expenses.models import SharedExpense
from apps.expenses.services import summary as expenses_summary
from apps.utilities.management.commands.seed_2026 import APARTMENT
from apps.utilities.management.commands.seed_history import builtin_dataset, read_history_sheet
from apps.utilities.models import (
    BillingPeriod,
    MeterReading,
    TariffVersion,
    UtilityParticipantShare,
    UtilityService,
)
from apps.utilities.schemas import PeriodIn
from apps.utilities.services import billing

REPO_WORKBOOK = Path(__file__).resolve().parents[4] / "NaKrzywka_Wydatki_Sprzątanko.xlsx"

SHEET_2025_TOTALS = {
    1: Decimal("906.79"),
    2: Decimal("804.68"),
    3: Decimal("570.30"),
    4: Decimal("413.22"),
    5: Decimal("332.62"),
    6: Decimal("348.82"),
    7: Decimal("390.23"),
    8: Decimal("362.59"),
    9: Decimal("342.40"),
    10: Decimal("533.02"),
    11: Decimal("618.18"),
    12: Decimal("990.12"),
}


@pytest.mark.django_db
def test_seed_history_seeds_2024_and_2025_on_top_of_2026() -> None:
    owner = User.objects.create_superuser(email="owner@example.com", display_name="Jacek")
    call_command("seed_2026", owner_email=owner.email)
    call_command("seed_history")

    apt = Apartment.objects.get(owner=owner, name=APARTMENT)
    periods_24 = list(apt.billing_periods.filter(year=2024).order_by("date_from"))
    periods_25 = list(apt.billing_periods.filter(year=2025).order_by("date_from"))
    periods_26 = list(apt.billing_periods.filter(year=2026).order_by("date_from"))
    assert len(periods_24) == 11  # Mar-Oct + 2 Nov subperiods + Dec
    assert len(periods_25) == 12
    assert len(periods_26) == 11

    for period in [*periods_24, *periods_25]:
        assert period.status == BillingPeriod.Status.PUBLISHED
        assert not period.include_rent
        shares = list(period.shares.all())
        assert sum(s.grand_total for s in shares) == billing.period_total(period)
        assert all(s.payment_status == UtilityParticipantShare.PaymentStatus.PAID for s in shares)

    for period in periods_25:
        delta = abs(billing.period_total(period) - SHEET_2025_TOTALS[period.month])
        assert delta <= Decimal("0.01")

    # 2024 occupancy & Nov move-out subperiods
    assert periods_24[0].month == 3
    assert periods_24[0].shares.count() == 1  # Mar 2024: Jacek alone
    assert periods_24[1].shares.count() == 2  # Apr 2024: Jacek + Mikolaj
    nov_move_out, nov_rest = periods_24[8], periods_24[9]
    assert nov_move_out.period_type == BillingPeriod.Type.MOVE_OUT
    assert nov_move_out.shares.count() == 3  # includes Lukasz
    assert nov_rest.period_type == BillingPeriod.Type.PARTIAL_SUBPERIOD
    assert nov_rest.shares.count() == 2
    elec_rest = nov_rest.entries.get(utility_service__code=UtilityService.Code.ELECTRICITY)
    trash_rest = nov_rest.entries.get(utility_service__code=UtilityService.Code.TRASH)
    assert elec_rest.override_cost_gross == Decimal("50.02")
    assert trash_rest.override_cost_gross == Decimal("0.00")

    # 2025 Room 2: Wspollokator (Jan-Aug), Lukasz (Sep-Oct), vacant (Nov), Krzysiek (Dec)
    wspollokator = User.objects.get(email="wspollokator@flatflow.invalid")
    lukasz = User.objects.get(email="lukasz@flatflow.invalid")
    krzysiek = User.objects.get(email="krzysiek@flatflow.invalid")
    assert wspollokator.display_name == "Współlokator"
    assert periods_25[0].shares.filter(tenancy__user=wspollokator).exists()
    assert periods_25[8].shares.filter(tenancy__user=lukasz).exists()
    assert periods_25[10].shares.count() == 2  # Nov 2025: Pokoj 2 vacant
    assert periods_25[11].shares.filter(tenancy__user=krzysiek).exists()

    # Historical tariffs stay EQUAL and strictly before 2026-01-01
    hist_tariffs = TariffVersion.objects.filter(
        utility_service__apartment=apt, is_template=False, valid_from__lt=date(2026, 1, 1)
    )
    assert hist_tariffs.count() == 14
    assert all(t.split_method == "EQUAL" for t in hist_tariffs)
    assert all(t.valid_to is not None and t.valid_to < date(2026, 1, 1) for t in hist_tariffs)

    # Reading continuity from 2024-12 -> 2025-01 -> 2026-01; Dec 2026 suggestions intact
    water_m1 = MeterReading.objects.filter(meter__name="Wodomierz 1")
    dec24 = water_m1.get(utility_entry__billing_period=periods_24[-1])
    jan25 = water_m1.get(utility_entry__billing_period=periods_25[0])
    dec25 = water_m1.get(utility_entry__billing_period=periods_25[-1])
    jan26 = water_m1.get(utility_entry__billing_period=periods_26[0])
    assert dec24.value_after == jan25.value_before
    assert dec25.value_after == jan26.value_before

    dec26 = billing.create_period(apt, PeriodIn(year=2026, month=12))
    suggestions = {s["meter_name"]: s["value_before"] for s in billing.reading_suggestions(dec26)}
    nov26_after = {
        r.meter.name: r.value_after
        for r in MeterReading.objects.filter(
            utility_entry__billing_period=periods_26[-1]
        ).select_related("meter")
    }
    assert suggestions == nov26_after

    # Clean purchases only (no Saldo / Wprowadzka) and yearly totals match workbook
    exp24 = apt.shared_expenses.filter(billing_year=2024)
    exp25 = apt.shared_expenses.filter(billing_year=2025)
    assert exp24.count() == 20
    assert exp25.count() == 21
    assert not SharedExpense.objects.filter(description__iregex="saldo|wprowadzka").exists()
    assert expenses_summary(apt, 2024, date(2024, 12, 31))["total"] == Decimal("566.61")
    assert expenses_summary(apt, 2025, date(2025, 12, 31))["total"] == Decimal("477.02")

    # Analytics aggregates 2024 Nov subperiods into 10 monthly points + 12 points for 2025
    series = billing.analytics(apt, [2024, 2025])
    elec_series = next(line for line in series if line["code"] == UtilityService.Code.ELECTRICITY)
    assert len(elec_series["points"]) == 22

    # Cleaning weeks: 52 for 2024, 52 for 2025, 48 for 2026 without 2025-12-29 collision
    slots24 = CleaningScheduleSlot.objects.filter(apartment=apt, iso_year=2024)
    slots25 = CleaningScheduleSlot.objects.filter(apartment=apt, iso_year=2025)
    slots26 = CleaningScheduleSlot.objects.filter(apartment=apt, iso_year=2026)
    assert slots24.count() == 52
    assert slots25.count() == 52
    assert slots26.count() == 48
    assert slots24.filter(is_skipped=True).count() == 13
    assert slots25.filter(is_skipped=True).count() == 3
    assert CleaningTaskAssignment.objects.filter(
        schedule_slot__apartment=apt,
        schedule_slot__iso_year__in=(2024, 2025),
        status=CleaningTaskAssignment.Status.DONE,
    ).count() == (52 - 13) + (52 - 3)


@pytest.mark.django_db
def test_seed_history_year_filter_order_and_idempotency() -> None:
    owner = User.objects.create_superuser(email="owner@example.com", display_name="Jacek")

    # Fresh DB: calling seed_history --year 2025 runs seed_2026 automatically, then seeds 2025 only
    call_command("seed_history", year=[2025])
    apt = Apartment.objects.get(owner=owner, name=APARTMENT)
    assert apt.billing_periods.filter(year=2024).count() == 0
    assert apt.billing_periods.filter(year=2025).count() == 12
    assert apt.billing_periods.filter(year=2026).count() == 11

    jacek_stay = apt.tenancies.get(user=owner)
    assert jacek_stay.start_date == date(2025, 1, 1)

    # Add 2024 and re-run everything idempotently
    call_command("seed_history", year=[2024])
    call_command("seed_history")
    jacek_stay.refresh_from_db()
    assert jacek_stay.start_date == date(2024, 1, 1)
    assert Tenancy.objects.filter(apartment=apt).count() == 9
    assert apt.billing_periods.count() == 34
    assert apt.shared_expenses.count() == 45
    assert apt.cleaning_slots.count() == 152


@pytest.mark.django_db
def test_seed_history_privacy_no_real_emails() -> None:
    User.objects.create_superuser(email="owner@example.com", display_name="Jacek")
    call_command("seed_history")
    assert not User.objects.filter(email__icontains="gmail").exists()


@pytest.mark.skipif(not REPO_WORKBOOK.exists(), reason="Optional Excel workbook not present")
def test_seed_history_builtin_matches_excel_workbook() -> None:
    for year in (2024, 2025):
        assert read_history_sheet(REPO_WORKBOOK, year) == builtin_dataset(year)
