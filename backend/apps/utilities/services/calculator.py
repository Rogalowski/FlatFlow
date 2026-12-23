"""Utility and rent calculator (spec section 5): pure Decimal arithmetic on plain data, no ORM.

``calculate(period, stays, charges)`` returns the gross cost of every charge and every stay's
share (``costs`` the costs alone: a family splits nothing). Each charge's gross is rounded to the
grosz and split by Largest Remainder, so the shares always add up to the period's gross total.
"""

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from apps.core.allocation import CENT, allocate

WEIGHT_QUANTUM = Decimal("0.0001")


class NoParticipants(ValueError):
    """A non-zero cost with nobody to pay it (everybody absent or opted out)."""

    def __init__(self, service_id: int) -> None:
        super().__init__(f"nobody shares the cost of utility {service_id}")
        self.service_id = service_id


@dataclass(frozen=True)
class Period:
    date_from: date
    date_to: date  # inclusive
    days_in_month: int
    include_rent: bool = False
    rent_mode: str = "BY_MONTH_DAYS"

    @property
    def days(self) -> int:
        return (self.date_to - self.date_from).days + 1


@dataclass(frozen=True)
class Stay:
    """A tenancy as the calculator needs it; ``exclusions`` maps a service id to opt-out ranges."""

    tenancy_id: int
    room_id: int
    room_weight: Decimal
    start: date
    end: date | None
    monthly_rent: Decimal | None = None
    exclusions: dict[int, list[tuple[date, date | None]]] = field(default_factory=dict)


@dataclass(frozen=True)
class Component:
    kind: str  # TariffComponent.Kind
    unit_price_net: Decimal


@dataclass(frozen=True)
class Charge:
    """One utility entry: tariff data plus the measured usage (or a manual gross override)."""

    service_id: int
    split_method: str  # SplitMethod
    vat_rate: Decimal
    conversion_factor: Decimal
    components: tuple[Component, ...]
    usage: Decimal = Decimal(0)
    override_gross: Decimal | None = None


@dataclass
class ShareResult:
    tenancy_id: int
    days_present: int
    room_weight: Decimal
    effective_weight: Decimal
    media: dict[int, Decimal]
    excluded: list[int]
    rent: Decimal

    @property
    def media_total(self) -> Decimal:
        return sum(self.media.values(), Decimal("0.00"))


@dataclass
class Result:
    gross: dict[int, Decimal]  # service id -> gross cost billed (the override, if any)
    calculated: dict[int, Decimal]  # service id -> gross cost from the tariff
    shares: list[ShareResult]


def overlap_days(a_from: date, a_to: date, b_from: date, b_to: date | None) -> int:
    """Days common to two inclusive date ranges (``b_to`` None = open-ended)."""
    end = min(a_to, b_to) if b_to is not None else a_to
    return max(0, (end - max(a_from, b_from)).days + 1)


def _days(period: Period, stay: Stay, service_id: int | None = None) -> int:
    """Days of the stay in the period; for a service, minus its opt-out days."""
    days = overlap_days(period.date_from, period.date_to, stay.start, stay.end)
    if service_id is None or not days:
        return days
    start = max(period.date_from, stay.start)
    end = min(period.date_to, stay.end) if stay.end else period.date_to
    excluded = sum(overlap_days(start, end, f, t) for f, t in stay.exclusions.get(service_id, []))
    return max(0, days - excluded)


def _on(stay: Stay, day: date, service_id: int | None) -> bool:
    """The person lives here that day (and, for a service, is not opted out of it)."""
    if day < stay.start or (stay.end is not None and day > stay.end):
        return False
    ranges = stay.exclusions.get(service_id, []) if service_id is not None else []
    return not any(f <= day and (t is None or day <= t) for f, t in ranges)


def _room_weights(period: Period, stays: list[Stay], service_id: int | None) -> list[Decimal]:
    """Day by day, each occupied room's weight is split among that day's occupants: a couple
    shares the weight, an empty day weighs nothing (normalization moves it to the others)."""
    weights = [Decimal(0)] * len(stays)
    for n in range(period.days):
        day = period.date_from + timedelta(days=n)
        here = [i for i, s in enumerate(stays) if _on(s, day, service_id)]
        occupants: dict[int, int] = {}
        for i in here:
            occupants[stays[i].room_id] = occupants.get(stays[i].room_id, 0) + 1
        for i in here:
            weights[i] += stays[i].room_weight / occupants[stays[i].room_id]
    return weights


def _weights(
    period: Period, stays: list[Stay], days: list[int], method: str, service_id: int
) -> list[Decimal]:
    """Person-days (EQUAL, PER_PERSON) or room weights (BY_ROOM_WEIGHT)."""
    if method == "BY_ROOM_WEIGHT":
        return _room_weights(period, stays, service_id)
    return [Decimal(d) for d in days]


def charge_gross(period: Period, charge: Charge, person_months: Decimal) -> Decimal:
    """Net = variable * usage * conversion + prorated fixed + flat + per person; gross with VAT."""
    net = Decimal(0)
    for component in charge.components:
        price = component.unit_price_net
        if component.kind == "VARIABLE_UNIT":
            net += price * charge.usage * charge.conversion_factor
        elif component.kind == "FIXED_MONTHLY_PRORATED":
            net += price * period.days / period.days_in_month
        elif component.kind == "FIXED_MONTHLY_FLAT":
            net += price
        else:  # PER_PERSON
            net += price * person_months
    return (net * (1 + charge.vat_rate)).quantize(CENT, ROUND_HALF_UP)


def rent(period: Period, stay: Stay, days: int) -> Decimal:
    """Rent for the days present: by the days of the month, or by an annual daily rate."""
    if not period.include_rent or not stay.monthly_rent or not days:
        return Decimal("0.00")
    if period.rent_mode == "ANNUAL_DAILY_RATE":
        days_in_year = 366 if calendar.isleap(period.date_from.year) else 365
        amount = stay.monthly_rent * 12 / days_in_year * days
    else:
        amount = stay.monthly_rent * days / period.days_in_month
    return amount.quantize(CENT, ROUND_HALF_UP)


def _cost(period: Period, charge: Charge, service_days: list[int]) -> tuple[Decimal, Decimal]:
    """(gross cost billed, gross cost from the tariff); ``service_days``: per stay present."""
    person_months = Decimal(sum(service_days)) / period.days_in_month
    calculated = charge_gross(period, charge, person_months)
    billed = charge.override_gross if charge.override_gross is not None else calculated
    return billed, calculated


def costs(period: Period, stays: list[Stay], charges: list[Charge]) -> Result:
    """Costs without shares: nobody has to live here in the period."""
    result = Result(gross={}, calculated={}, shares=[])
    for charge in charges:
        days = [_days(period, s, charge.service_id) for s in stays]
        billed, calculated = _cost(period, charge, days)
        result.gross[charge.service_id] = billed
        result.calculated[charge.service_id] = calculated
    return result


def calculate(period: Period, stays: list[Stay], charges: list[Charge]) -> Result:
    """Costs of the charges and the shares of the stays present in the period."""
    present = [s for s in stays if _days(period, s)]
    days = [_days(period, s) for s in present]
    shares = [
        ShareResult(
            tenancy_id=s.tenancy_id,
            days_present=d,
            room_weight=s.room_weight,
            effective_weight=Decimal("0.0000"),
            media={},
            excluded=[],
            rent=rent(period, s, d),
        )
        for s, d in zip(present, days, strict=True)
    ]
    room_weights = _room_weights(period, present, None)
    if sum(room_weights, Decimal(0)) > 0:
        normalized = allocate(Decimal("1.0000"), room_weights, WEIGHT_QUANTUM)
        for share, weight in zip(shares, normalized, strict=True):
            share.effective_weight = weight

    gross: dict[int, Decimal] = {}
    calculated: dict[int, Decimal] = {}
    for charge in charges:
        service_days = [_days(period, s, charge.service_id) for s in present]
        cost, calculated[charge.service_id] = _cost(period, charge, service_days)
        gross[charge.service_id] = cost
        weights = _weights(period, present, service_days, charge.split_method, charge.service_id)
        if sum(weights, Decimal(0)) <= 0:
            if cost:
                raise NoParticipants(charge.service_id)
            amounts = [Decimal("0.00")] * len(shares)
        else:
            amounts = allocate(cost, weights)
        for share, amount, d_all, d_service in zip(
            shares, amounts, days, service_days, strict=True
        ):
            share.media[charge.service_id] = amount
            if d_service < d_all:
                share.excluded.append(charge.service_id)
    return Result(gross=gross, calculated=calculated, shares=shares)


def month_bounds(year: int, month: int) -> tuple[date, date, int]:
    """First and last day of a month and its length."""
    days = calendar.monthrange(year, month)[1]
    first = date(year, month, 1)
    return first, first + timedelta(days=days - 1), days
