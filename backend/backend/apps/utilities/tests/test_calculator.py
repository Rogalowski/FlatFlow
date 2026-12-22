from datetime import date
from decimal import Decimal as D

import pytest

from apps.utilities.services.calculator import (
    Charge,
    Component,
    NoParticipants,
    Period,
    Result,
    Stay,
    calculate,
    charge_gross,
)

JUNE = Period(date(2026, 6, 1), date(2026, 6, 30), 30)
W1, W2, W3 = D("0.4418"), D("0.2971"), D("0.2611")
Ranges = dict[int, list[tuple[date, date | None]]]


def stay(
    tid: int,
    room: int,
    weight: D,
    end: date | None = None,
    monthly_rent: D | None = None,
    exclusions: Ranges | None = None,
) -> Stay:
    return Stay(tid, room, weight, date(2026, 1, 1), end, monthly_rent, exclusions or {})


def flat(service: int, gross: str, split: str = "EQUAL") -> Charge:
    """A charge with a fixed gross (override), to check the split alone."""
    return Charge(service, split, D(0), D(1), (), override_gross=D(gross))


def amounts(result: Result, service: int) -> list[D]:
    return [s.media[service] for s in result.shares]


def test_gas_formula_matches_the_sheet() -> None:
    # January 2026: 176 m3, 31 of 31 days: the sheet's 768.4520971 rounds to 768.45
    gas = Charge(
        1,
        "BY_ROOM_WEIGHT",
        D("0.23"),
        D("11.533"),
        (
            Component("VARIABLE_UNIT", D("0.239")),
            Component("VARIABLE_UNIT", D("0.05682")),
            Component("FIXED_MONTHLY_PRORATED", D("15.49")),
            Component("FIXED_MONTHLY_PRORATED", D("8.81")),
        ),
        usage=D(176),
    )
    assert charge_gross(Period(date(2026, 1, 1), date(2026, 1, 31), 31), gas, D(3)) == D("768.45")


def test_shares_always_sum_to_the_gross() -> None:
    stays = [stay(1, 1, W1), stay(2, 2, W2), stay(3, 3, W3)]
    result = calculate(JUNE, stays, [flat(1, "100.00", "BY_ROOM_WEIGHT"), flat(2, "100.00")])
    assert amounts(result, 1) == [D("44.18"), D("29.71"), D("26.11")]
    assert amounts(result, 2) == [D("33.34"), D("33.33"), D("33.33")]
    assert sum(s.media_total for s in result.shares) == D("200.00")


def test_spec3_vacant_room_normalizes_weights_and_spares_the_owner() -> None:
    # Rooms 1 and 3 occupied, room 2 empty, the owner lives elsewhere (no stay)
    trash = Charge(3, "EQUAL", D(0), D(1), (Component("PER_PERSON", D("10.80")),))
    result = calculate(
        JUNE, [stay(1, 1, W1), stay(3, 3, W3)], [flat(1, "100.00", "BY_ROOM_WEIGHT"), trash]
    )
    assert [s.effective_weight for s in result.shares] == [D("0.6285"), D("0.3715")]
    assert amounts(result, 1) == [D("62.85"), D("37.15")]
    assert result.gross[3] == D("21.60")  # trash x 2 people
    assert amounts(result, 3) == [D("10.80"), D("10.80")]
    assert [s.tenancy_id for s in result.shares] == [1, 3]


def test_spec4_internet_opt_out_pays_nothing() -> None:
    internet = Charge(5, "EQUAL", D(0), D(1), (Component("FIXED_MONTHLY_PRORATED", D(60)),))
    opted_out = stay(2, 2, W2, exclusions={5: [(date(2026, 1, 1), None)]})
    result = calculate(JUNE, [stay(1, 1, W1), opted_out, stay(3, 3, W3)], [internet])
    assert amounts(result, 5) == [D("30.00"), D("0.00"), D("30.00")]
    assert [s.excluded for s in result.shares] == [[], [5], []]


def test_opt_out_from_the_middle_of_the_period_counts_days() -> None:
    from_16th = stay(2, 2, W2, exclusions={5: [(date(2026, 6, 16), None)]})
    result = calculate(JUNE, [stay(1, 1, W1), from_16th], [flat(5, "45.00")])
    assert amounts(result, 5) == [D("30.00"), D("15.00")]  # 30 : 15 person-days


def test_a_couple_shares_the_weight_of_their_room() -> None:
    couple = [stay(1, 1, W1), stay(2, 2, W2), stay(3, 2, W2)]
    result = calculate(JUNE, couple, [flat(1, "100.00", "BY_ROOM_WEIGHT"), flat(2, "90.00")])
    assert amounts(result, 1) == [D("59.79"), D("20.11"), D("20.10")]  # 0.4418 : 0.2971 / 2 x 2
    assert amounts(result, 2) == [D("30.00"), D("30.00"), D("30.00")]  # each person counts


def test_part_of_the_period_lowers_the_room_weight() -> None:
    left_on_15th = stay(2, 2, W2, end=date(2026, 6, 15))
    result = calculate(JUNE, [stay(1, 1, W1), left_on_15th], [flat(1, "100.00", "BY_ROOM_WEIGHT")])
    # 0.4418 x 30/30 : 0.2971 x 15/30
    assert amounts(result, 1) == [D("74.84"), D("25.16")]
    assert [s.days_present for s in result.shares] == [30, 15]


def test_per_person_fee_is_prorated_in_a_sub_period() -> None:
    first_half = Period(date(2026, 6, 1), date(2026, 6, 15), 30)
    trash = Charge(3, "EQUAL", D(0), D(1), (Component("PER_PERSON", D("10.80")),))
    result = calculate(first_half, [stay(1, 1, W1), stay(2, 2, W2), stay(3, 3, W3)], [trash])
    assert result.gross[3] == D("16.20")  # 3 people x 15/30 of a month


def test_rent_by_month_days_and_by_annual_daily_rate() -> None:
    tenant = stay(2, 2, W2, monthly_rent=D("1000.00"), end=date(2026, 6, 15))
    by_month = Period(date(2026, 6, 1), date(2026, 6, 30), 30, include_rent=True)
    annual = Period(
        date(2026, 6, 1), date(2026, 6, 30), 30, include_rent=True, rent_mode="ANNUAL_DAILY_RATE"
    )
    assert calculate(by_month, [tenant], []).shares[0].rent == D("500.00")
    assert calculate(annual, [tenant], []).shares[0].rent == D("493.15")  # 1000 x 12 / 365 x 15
    assert calculate(JUNE, [tenant], []).shares[0].rent == D("0.00")  # include_rent off


def test_nobody_to_pay_a_cost() -> None:
    opted_out = stay(1, 1, W1, exclusions={5: [(date(2026, 1, 1), None)]})
    with pytest.raises(NoParticipants):
        calculate(JUNE, [opted_out], [flat(5, "60.00")])
    assert amounts(calculate(JUNE, [opted_out], [flat(5, "0.00")]), 5) == [D("0.00")]


def test_override_wins_but_the_tariff_cost_is_kept() -> None:
    internet = Charge(
        5, "EQUAL", D(0), D(1), (Component("FIXED_MONTHLY_PRORATED", D(60)),), override_gross=D(50)
    )
    result = calculate(JUNE, [stay(1, 1, W1)], [internet])
    assert (result.gross[5], result.calculated[5]) == (D(50), D("60.00"))


def test_a_couple_leaving_mid_period_weighs_like_a_single_person() -> None:
    # Room 2 occupied on days 1-20 of 30, by a couple or by one person: the room weighs 20/30
    gas = [flat(1, "100.00", "BY_ROOM_WEIGHT")]
    end = date(2026, 6, 20)
    couple = calculate(
        JUNE, [stay(1, 1, W1), stay(2, 2, W2, end=end), stay(3, 2, W2, end=end)], gas
    )
    single = calculate(JUNE, [stay(1, 1, W1), stay(2, 2, W2, end=end)], gas)
    assert amounts(single, 1) == [D("69.05"), D("30.95")]
    assert amounts(couple, 1) == [D("69.04"), D("15.48"), D("15.48")]


def test_overlapping_stays_in_one_room_share_the_common_days() -> None:
    # Old tenant until the 15th, the new one from the 10th: days 10-15 the room weight is halved
    stays = [
        stay(1, 1, W1),
        stay(2, 2, W2, end=date(2026, 6, 15)),
        Stay(3, 2, W2, date(2026, 6, 10), None),
    ]
    result = calculate(JUNE, stays, [flat(1, "100.00", "BY_ROOM_WEIGHT")])
    # room 2: 9 days alone + 6 halves = 12 days for the old one, 6 halves + 15 days = 18 for the new
    assert amounts(result, 1) == [D("59.79"), D("16.08"), D("24.13")]
