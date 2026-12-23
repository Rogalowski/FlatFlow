"""The data of a month or year report (R4-R6 of stage 8): what the user sees in the app, summed.

Utilities: the published periods the user sees (``visible_periods``), the apartment's cost per
utility and the sums per person; another person's rent, totals and payments only when the owner
shares them (``Apartment.residents_see``), else ``None`` (the PDF prints a dash); a family has the
costs only, no sums per person. Purchases: the
entries of the month (by date) or of the year (by billing year), the same for every member.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from django.db.models import Q

from apps.accounts.models import User
from apps.apartments.access import Membership
from apps.apartments.models import Apartment, ApartmentModule
from apps.expenses.models import SharedExpense
from apps.utilities.models import BillingPeriod, UtilityEntry, UtilityParticipantShare
from apps.utilities.services import calculator
from apps.utilities.services.billing import PUBLISHED_STATES, visible_periods

Scope = Literal["all", "utilities", "expenses"]
ZERO = Decimal("0.00")


@dataclass
class UtilityCost:
    """One utility in the report: the apartment's usage (``None`` = nothing measured) and cost."""

    name: str
    unit: str
    usage: Decimal | None
    cost: Decimal = ZERO


@dataclass
class PersonSums:
    """One person over the periods; the rent-related sums are ``None`` when hidden."""

    user: User
    days: int = 0
    media: Decimal = ZERO
    rent: Decimal | None = ZERO
    adjustment: Decimal | None = ZERO
    total: Decimal | None = ZERO
    paid: Decimal | None = ZERO
    remaining: Decimal | None = ZERO


@dataclass
class UtilitiesPart:
    periods: list[BillingPeriod]
    costs: list[UtilityCost]
    people: list[PersonSums]
    with_rent: bool


@dataclass
class ExpensesPart:
    entries: list[SharedExpense]
    people: list[tuple[User, Decimal]]
    total: Decimal


@dataclass
class Report:
    apartment: Apartment
    viewer: User
    year: int
    month: int | None
    scope: Scope
    date_from: date
    date_to: date
    utilities: UtilitiesPart | None = None
    expenses: ExpensesPart | None = None


def build(membership: Membership, user: User, year: int, month: int | None, scope: Scope) -> Report:
    if month:
        first, last, _ = calculator.month_bounds(year, month)
    else:
        first, last = date(year, 1, 1), date(year, 12, 31)
    report = Report(membership.apartment, user, year, month, scope, first, last)
    if scope in ("all", "utilities"):
        report.utilities = _utilities(membership, user, year, month)
    if scope in ("all", "expenses"):
        report.expenses = _expenses(membership.apartment, year, month)
    return report


def _add(value: Decimal | None, amount: Decimal | None) -> Decimal | None:
    """A sum stays hidden once one of its parts is."""
    return None if value is None or amount is None else value + amount


def _utilities(membership: Membership, user: User, year: int, month: int | None) -> UtilitiesPart:
    periods_qs = visible_periods(membership, user).filter(status__in=PUBLISHED_STATES, year=year)
    if month:
        periods_qs = periods_qs.filter(month=month)
    periods = list(periods_qs.order_by("date_from", "id"))

    costs: dict[int, UtilityCost] = {}
    entries = (
        UtilityEntry.objects.filter(billing_period__in=periods)
        .select_related("utility_service")
        .prefetch_related("readings")
        .order_by("utility_service__sort_order", "utility_service_id", "billing_period__date_from")
    )
    for entry in entries:
        service = entry.utility_service
        line = costs.setdefault(service.pk, UtilityCost(service.name, service.unit, None))
        measured = entry.readings.all() or entry.manual_quantity is not None
        if measured and entry.calculated_usage is not None:
            line.usage = (line.usage or Decimal(0)) + entry.calculated_usage
        cost = entry.override_cost_gross
        line.cost += cost if cost is not None else entry.calculated_cost_gross or ZERO

    apartment = membership.apartment
    shares = UtilityParticipantShare.objects.filter(billing_period__in=periods).select_related(
        "tenancy__user"
    )
    if apartment.is_family:
        return UtilitiesPart(periods, list(costs.values()), [], with_rent=False)
    manages = membership.can_manage(ApartmentModule.BILLING)
    if not manages and apartment.residents_see == Apartment.ResidentsSee.NONE:
        shares = shares.filter(tenancy__user=user)
    people: dict[int, PersonSums] = {}
    for share in shares.order_by("billing_period__date_from", "tenancy__room__sort_order", "id"):
        person = share.tenancy.user
        sums = people.setdefault(person.pk, PersonSums(person))
        full = manages or person.pk == user.pk or apartment.residents_see_rents
        sums.days += share.days_present
        sums.media += share.media_total
        sums.rent = _add(sums.rent, share.rent_amount if full else None)
        sums.adjustment = _add(sums.adjustment, share.manual_adjustment if full else None)
        sums.total = _add(sums.total, share.grand_total if full else None)
        sums.paid = _add(sums.paid, share.amount_paid if full else None)
        sums.remaining = _add(sums.remaining, share.remaining_amount if full else None)
    with_rent = any(p.include_rent for p in periods) or any(
        s.rent or s.adjustment for s in people.values()
    )
    return UtilitiesPart(periods, list(costs.values()), list(people.values()), with_rent)


def _expenses(apartment: Apartment, year: int, month: int | None) -> ExpensesPart:
    """A month: what was bought (and adjusted) in it, by date; a year: its book
    (``billing_year``, with the join equalization and the carry-over), as in the Purchases
    view. The equalization and the carry-over are bookkeeping of the year, not events of the
    month they are dated in (January would show last year's balance)."""
    events = (SharedExpense.EntryType.PURCHASE, SharedExpense.EntryType.ADJUSTMENT)
    scope = (
        Q(expense_date__year=year, expense_date__month=month, entry_type__in=events)
        if month
        else Q(billing_year=year)
    )
    entries = list(
        apartment.shared_expenses.filter(scope)
        .select_related("paid_by")
        .order_by("expense_date", "id")
    )
    sums: dict[int, tuple[User, Decimal]] = {}
    for entry in entries:
        person, total = sums.get(entry.paid_by_id, (entry.paid_by, ZERO))
        sums[entry.paid_by_id] = (person, total + entry.amount)
    people = sorted(sums.values(), key=lambda item: (-item[1], item[0].display_name))
    return ExpensesPart(entries, people, sum((e.amount for e in entries), ZERO))
