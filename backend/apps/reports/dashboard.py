"""The apartment dashboard and the list of the user's apartments (R10, R11 of stage 8).

Both read only what the user may see elsewhere: the apartment's utility costs as on the charts
page, his own shares, and the others' shares only as their owner or manager (what is left to
collect). A family has no shares, so nothing to pay or collect.
The number of queries does not grow with the data (one query per kind of data).
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import Count, F, Max, Q, QuerySet, Sum

from apps.accounts.models import User
from apps.accounts.naming import person_name
from apps.apartments.access import Membership, managed_ids, member_apartments
from apps.apartments.models import Apartment, ApartmentKind, ApartmentModule, Tenancy
from apps.audit.models import AuditEntry
from apps.cleaning.models import CleaningTaskAssignment
from apps.cleaning.services import week_of
from apps.cleaning.services import weeks as cleaning_weeks
from apps.expenses.models import SharedExpense
from apps.expenses.services import summary
from apps.maintenance.models import MaintenanceItem
from apps.maintenance.services import next_due
from apps.utilities.models import BillingPeriod, UtilityParticipantShare
from apps.utilities.services.billing import PUBLISHED_STATES, analytics
from apps.waste.services import upcoming as waste_upcoming

Assignment = CleaningTaskAssignment
Share = UtilityParticipantShare
ZERO = Decimal("0.00")
WEEKS = 4
SERIES = 6
OPEN_SHARES = 4


@dataclass
class Due:
    """What is left to pay in one apartment: the owner's (or a manager's) view of the others'
    shares, without the owner's own (he does not pay himself), and the user's own shares
    (published periods only)."""

    to_collect: Decimal = ZERO
    open_count: int = 0
    overdue_count: int = 0
    own_due: Decimal = ZERO
    own_overdue_count: int = 0


def _unpaid() -> QuerySet[Share]:
    return (
        Share.objects.filter(billing_period__status__in=PUBLISHED_STATES)
        .exclude(payment_status=Share.PaymentStatus.PAID)
        .exclude(billing_period__apartment__kind=ApartmentKind.FAMILY)
    )


def _of_others(user: User, managed: set[int]) -> QuerySet[Share]:
    """What the others still pay in the apartments he manages: without the owner's own shares
    (he does not pay himself)."""
    return (
        _unpaid()
        .filter(billing_period__apartment__in=managed)
        .exclude(tenancy__user=user)
        .exclude(tenancy__user=F("billing_period__apartment__owner"))
    )


def dues(user: User, apartments: list[Apartment], today: date, managed: set[int]) -> dict[int, Due]:
    """Per apartment id (``managed``: the ones he manages); two queries for any number of them."""
    found = {a.pk: Due() for a in apartments}
    late = Q(due_date__lt=today)
    others = (
        _of_others(user, managed)
        .values("billing_period__apartment")
        .annotate(
            due=Sum("remaining_amount"),
            count=Count("id"),
            late_count=Count("id", filter=late),
        )
    )
    for row in others:
        due = found[row["billing_period__apartment"]]
        due.to_collect = row["due"] or ZERO
        due.open_count = row["count"]
        due.overdue_count = row["late_count"]
    own = (
        _unpaid()
        .filter(billing_period__apartment__in=list(found), tenancy__user=user)
        .values("billing_period__apartment")
        .annotate(due=Sum("remaining_amount"), late_count=Count("id", filter=late))
    )
    for line in own:
        due = found[line["billing_period__apartment"]]
        due.own_due = line["due"] or ZERO
        due.own_overdue_count = line["late_count"]
    return found


def _my_next(apartment_ids: list[int], user: User, today: date) -> QuerySet[Assignment]:
    """The user's pending duties from today on, soonest first (the model's order)."""
    return (
        Assignment.objects.filter(
            schedule_slot__apartment__in=apartment_ids,
            assigned_users=user,
            status=Assignment.Status.PENDING,
            schedule_slot__is_skipped=False,
            schedule_slot__week_end__gte=today,
        )
        .filter(Q(assigned_date__isnull=True) | Q(assigned_date__gte=today))
        .select_related("duty_type", "schedule_slot")
    )


# --- The dashboard ---------------------------------------------------------------------------


def _month_before(year: int, month: int) -> tuple[int, int]:
    return (year, month - 1) if month > 1 else (year - 1, 12)


def _utilities(membership: Membership) -> dict[str, Any]:
    """The apartment's gross utilities per month, as on the charts page (every role alike);
    only the last two years with a published bill are read (6 months back at most)."""
    apartment = membership.apartment
    newest_year = apartment.billing_periods.filter(status__in=PUBLISHED_STATES).aggregate(
        year=Max("year")
    )["year"]
    months: dict[tuple[int, int], Decimal] = {}
    years = [newest_year - 1, newest_year] if newest_year else []
    for line in analytics(apartment, years) if years else []:
        for cost in line["points"]:
            key = (cost["year"], cost["month"])
            months[key] = months.get(key, ZERO) + cost["cost"]
    draft = None
    if membership.can_manage(ApartmentModule.BILLING):
        newest = (
            apartment.billing_periods.filter(status=BillingPeriod.Status.DRAFT)
            .order_by("-date_from", "-id")
            .first()
        )
        draft = {"id": newest.pk, "label": newest.label} if newest else None
    if not months:
        return {
            "latest": None,
            "change_percent": None,
            "series": [],
            "draft": draft,
        }

    def point(key: tuple[int, int]) -> dict[str, Any]:
        return {"year": key[0], "month": key[1], "cost": months.get(key)}

    latest = max(months)
    before = _month_before(*latest)
    change = None
    if months.get(before):
        ratio = (months[latest] - months[before]) / months[before] * 100
        change = ratio.quantize(Decimal("0.1"), ROUND_HALF_UP)
    series = [latest]
    while len(series) < SERIES:
        series.insert(0, _month_before(*series[0]))
    return {
        "latest": point(latest),
        "change_percent": change,
        "series": [point(key) for key in series],
        "draft": draft,
    }


def _payments(membership: Membership, user: User, today: date, lives: bool) -> dict[str, Any]:
    apartment = membership.apartment
    managed = {apartment.pk} if membership.can_manage(ApartmentModule.BILLING) else set()
    due = dues(user, [apartment], today, managed)[apartment.pk]
    found: dict[str, Any] = dict.fromkeys(
        (
            "own_due",
            "own_overdue_count",
            "own_next",
            "to_collect",
            "paid_count",
            "share_count",
            "open_count",
            "open",
        )
    )
    if apartment.is_family:
        return found
    if lives:
        oldest = (
            _unpaid()
            .filter(billing_period__apartment=apartment, tenancy__user=user)
            .select_related("billing_period")
            .order_by("billing_period__date_from", "id")
            .first()
        )
        found |= {
            "own_due": due.own_due,
            "own_overdue_count": due.own_overdue_count,
            "own_next": oldest
            and {
                "billing_period_id": oldest.billing_period_id,
                "label": oldest.billing_period.label,
                "due_date": oldest.due_date,
                "remaining_amount": oldest.remaining_amount,
                "payment_status": oldest.payment_status,
            },
        }
    if membership.can_manage(ApartmentModule.BILLING):
        last = (
            apartment.billing_periods.filter(status__in=PUBLISHED_STATES)
            .order_by("-date_from", "-id")
            .first()
        )
        waiting = (
            _of_others(user, managed)
            .select_related("billing_period", "tenancy__user")
            .order_by(F("due_date").asc(nulls_last=True), "id")[:OPEN_SHARES]
        )
        # The same shares as ``to_collect``
        counts = (
            Share.objects.filter(billing_period=last)
            .exclude(tenancy__user=user)
            .exclude(tenancy__user=apartment.owner_id)
            .aggregate(
                shares_all=Count("id"),
                shares_paid=Count("id", filter=Q(payment_status=Share.PaymentStatus.PAID)),
            )
        )
        found |= {
            "to_collect": due.to_collect,
            "paid_count": counts["shares_paid"] if last else None,
            "share_count": counts["shares_all"] if last else None,
            "open_count": due.open_count,
            "open": [
                {
                    "share_id": share.pk,
                    "label": share.billing_period.label,
                    "display_name": person_name(share.tenancy.user, user.preferred_language),
                    "color_hex": share.tenancy.user.color_hex,
                    "due_date": share.due_date,
                    "remaining_amount": share.remaining_amount,
                }
                for share in waiting
            ],
        }
    return found


def _expenses(apartment: Apartment, today: date, language: str) -> dict[str, Any]:
    book = summary(apartment, today.year, today, language)
    purchases = Q(entry_type=SharedExpense.EntryType.PURCHASE)
    spent = apartment.shared_expenses.aggregate(
        year=Sum("amount", filter=purchases & Q(billing_year=today.year)),
        month=Sum(
            "amount",
            filter=purchases & Q(expense_date__year=today.year, expense_date__month=today.month),
        ),
    )
    return {
        "billing_year": today.year,
        "year_spent": spent["year"] or ZERO,
        "month_spent": spent["month"] or ZERO,
        "next_user": next((r for r in book["residents"] if r["is_next"]), None),
    }


@dataclass
class _Week:
    week_start: date
    week_end: date
    planned: bool = False
    is_skipped: bool = False
    assignments: list[Assignment] = field(default_factory=list)


def _cleaning(apartment: Apartment, user: User, today: date) -> dict[str, Any]:
    this_week = week_of(apartment, today)
    slots = {
        s.week_start: s
        for s in cleaning_weeks(apartment, this_week, this_week + timedelta(weeks=WEEKS, days=-1))
    }
    weeks = []
    for i in range(WEEKS):
        start = this_week + timedelta(weeks=i)
        week = _Week(start, start + timedelta(days=6))
        slot = slots.get(start)
        if slot is not None:
            week.is_skipped = slot.is_skipped
            week.assignments = list(slot.assignments.all())
            week.planned = slot.is_skipped or bool(week.assignments)
        weeks.append(week)
    current = [a for a in weeks[0].assignments if a.status != Assignment.Status.SKIPPED]
    mine = _my_next([apartment.pk], user, today).prefetch_related("assigned_users").first()
    return {
        "has_duties": apartment.cleaning_duties.filter(is_active=True).exists(),
        "week": weeks[0],
        "unplanned_weeks": sum(1 for w in weeks if not w.planned),
        "current_done": sum(1 for a in current if a.status == Assignment.Status.DONE),
        "current_total": len(current),
        "my_next": mine,
    }


def _maintenance(apartment: Apartment) -> list[MaintenanceItem]:
    dated = [(due, item) for item in apartment.maintenance_items.all() if (due := next_due(item))]
    return [item for _, item in sorted(dated, key=lambda pair: (pair[0], pair[1].pk))[:3]]


def dashboard(membership: Membership, user: User, today: date) -> dict[str, Any]:
    apartment = membership.apartment
    lives = apartment.tenancies.filter(user=user).exists()  # also a former resident: he may owe
    return {
        "today": today,
        "utilities": _utilities(membership),
        "payments": _payments(membership, user, today, lives),
        "expenses": _expenses(apartment, today, user.preferred_language),
        "cleaning": _cleaning(apartment, user, today),
        "maintenance": _maintenance(apartment),
        "waste": waste_upcoming(apartment, today),
        # The entries of a part switched off have nowhere to lead
        "activity": list(
            AuditEntry.objects.filter(
                apartment=apartment, module__in=apartment.modules
            ).select_related("actor")[:5]
        ),
    }


# --- The list of apartments --------------------------------------------------------------------


def _role(apartment: Apartment, user: User, stays: list[Tenancy], today: date) -> str:
    covering = any(
        s.start_date <= today and (s.end_date is None or s.end_date >= today) for s in stays
    )
    if apartment.owner_id == user.pk:
        return "OWNER_RESIDENT" if covering else "OWNER"
    ongoing = any(
        s.status != Tenancy.Status.ARCHIVED and (s.end_date is None or s.end_date >= today)
        for s in stays
    )
    return "TENANT" if ongoing else "FORMER"


def overview(user: User, today: date) -> list[dict[str, Any]]:
    """The user's apartments with the numbers of the switcher; the same number of queries for
    any number of apartments."""
    apartments = list(member_apartments(user))
    ids = [a.pk for a in apartments]
    stays: dict[int, list[Tenancy]] = {}
    for stay in Tenancy.objects.filter(user=user, apartment__in=ids):
        stays.setdefault(stay.apartment_id, []).append(stay)
    living = dict(
        Tenancy.objects.filter(apartment__in=ids, start_date__lte=today)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
        .values("apartment")
        .annotate(people=Count("user", distinct=True))
        .values_list("apartment", "people")
    )
    due = dues(user, apartments, today, managed_ids(user, ApartmentModule.BILLING))
    cleaning: dict[int, Assignment] = {}
    for assignment in _my_next(ids, user, today):
        cleaning.setdefault(assignment.schedule_slot.apartment_id, assignment)
    cards = []
    for apartment in apartments:
        role = _role(apartment, user, stays.get(apartment.pk, []), today)
        owner = apartment.owner_id == user.pk
        money = due[apartment.pk]
        duty = cleaning.get(apartment.pk) if apartment.uses(ApartmentModule.CLEANING) else None
        bills = apartment.uses(ApartmentModule.BILLING) and not apartment.is_family
        cards.append(
            {
                "id": apartment.pk,
                "name": apartment.name,
                "address": apartment.address,
                "is_owner": owner,
                "kind": apartment.kind,
                "role": role,
                "theme_preset": apartment.theme_preset,
                "residents_count": None if role == "FORMER" else living.get(apartment.pk, 0),
                "amount": (money.to_collect if owner else money.own_due) if bills else None,
                "overdue": bool(money.overdue_count if owner else money.own_overdue_count),
                "next_cleaning": duty
                and {
                    "week_start": duty.schedule_slot.week_start,
                    "assigned_date": duty.assigned_date,
                    "duty_name": duty.duty_type.name,
                },
            }
        )
    return cards
