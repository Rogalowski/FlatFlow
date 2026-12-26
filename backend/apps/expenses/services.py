"""Shared purchases: yearly sums, the buying queue, join equalization and the year rollover."""

from datetime import date, datetime
from decimal import Decimal
from functools import partial
from typing import TYPE_CHECKING, Any

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.naming import person_name
from apps.apartments.access import Membership, cut_off
from apps.apartments.models import Apartment, ApartmentKind, ApartmentModule
from apps.apartments.services import residents
from apps.audit.services import Action, Module, diff, record, snapshot
from apps.core.errors import ApiError
from apps.expenses.models import SharedExpense
from apps.notifications.models import Notification
from apps.notifications.services import (
    REMINDER_HOUR,
    Reminders,
    last_notified,
    notify,
    notify_members,
)

if TYPE_CHECKING:
    from apps.expenses.schemas import ExpenseIn

Entry = SharedExpense.EntryType
ZERO = Decimal("0.00")
CLOSING_DAY = 6  # of January: five days to add the purchases missing in the old year
# Fields of a purchase kept in the change log
LOGGED = ("expense_date", "amount", "description", "paid_by_id", "billing_year", "entry_type")


def reference_day(year: int, today: date) -> date:
    """The day whose residents count for a year: today, kept inside that year."""
    return min(max(today, date(year, 1, 1)), date(year, 12, 31))


def _people(apartment: Apartment, on: date) -> list[User]:
    """Residents of the day, each once, by the start of their stay."""
    seen: dict[int, User] = {}
    for tenancy in residents(apartment, on):
        seen.setdefault(tenancy.user_id, tenancy.user)
    return list(seen.values())


def totals(apartment: Apartment, year: int, users: list[User]) -> dict[int, Decimal]:
    sums = dict(
        apartment.shared_expenses.filter(billing_year=year, paid_by__in=users)
        .values("paid_by")
        .annotate(total=Sum("amount"))
        .values_list("paid_by", "total")
    )
    return {u.pk: sums.get(u.pk) or ZERO for u in users}


def summary(apartment: Apartment, year: int, today: date, language: str = "pl") -> dict[str, Any]:
    """Yearly sums of the residents of the reference day and who buys next (the lowest sum;
    a tie goes to the longer stay). Names in ``language`` (a deleted account is marked)."""
    people = _people(apartment, reference_day(year, today))
    sums = totals(apartment, year, people)
    next_user = min(people, key=lambda u: sums[u.pk], default=None)
    total = apartment.shared_expenses.filter(billing_year=year).aggregate(t=Sum("amount"))["t"]
    return {
        "billing_year": year,
        "total": total or ZERO,
        "next_user_id": next_user.pk if next_user else None,
        "residents": [
            {
                "user_id": u.pk,
                "display_name": person_name(u, language),
                "color_hex": u.color_hex,
                "total": sums[u.pk],
                "is_next": u == next_user,
            }
            for u in people
        ],
    }


def get_expense(apartment: Apartment, expense_id: int) -> SharedExpense:
    expense = apartment.shared_expenses.select_related("paid_by").filter(pk=expense_id).first()
    if expense is None:
        raise ApiError(404, "not_found", "Not found")
    return expense


def _check_payer(apartment: Apartment, payer_id: int, on: date) -> User:
    for person in _people(apartment, on):
        if person.pk == payer_id:
            return person
    raise ApiError(400, "not_a_resident", "The payer does not live in the apartment then")


def _check_entry(membership: Membership, entry_type: str, amount: Decimal) -> None:
    if entry_type not in (Entry.PURCHASE, Entry.ADJUSTMENT):
        raise ApiError(400, "invalid_entry_type", "Use equalize-join or rollover-year")
    if entry_type == Entry.ADJUSTMENT and not membership.can_manage(ApartmentModule.EXPENSES):
        raise ApiError(403, "manager_required", "Only the owner or a manager adds adjustments")
    if entry_type == Entry.PURCHASE and amount <= 0:
        raise ApiError(400, "invalid_amount", "A purchase must be more than 0")


def add_expense(membership: Membership, user: User, data: ExpenseIn, today: date) -> SharedExpense:
    """A participant adds his own purchases; a manager any resident's, and adjustments."""
    apartment = membership.apartment
    _check_entry(membership, data.entry_type, data.amount)
    payer_id = (
        data.paid_by_id
        if membership.can_manage(ApartmentModule.EXPENSES) and data.paid_by_id
        else user.pk
    )
    payer = _check_payer(apartment, payer_id, data.expense_date)
    with transaction.atomic():
        expense = SharedExpense.objects.create(
            apartment=apartment,
            paid_by=payer,
            expense_date=data.expense_date,
            billing_year=data.billing_year or data.expense_date.year,
            amount=data.amount,
            description=data.description,
            entry_type=data.entry_type,
            created_by=user,
        )
        _log(user, Action.CREATED, expense, {}, notify_others=data.entry_type != Entry.PURCHASE)
    _tell_others(expense, user, today)  # a purchase: EXPENSE_ADDED with the queue instead
    return expense


def _log(
    actor: User | None,
    action: str,
    expense: SharedExpense,
    before: dict[str, Any],
    notify_others: bool = True,
) -> None:
    """The change log (G4 of stage 6): ``before`` = {} when created; deleted: the snapshot."""
    now = {} if action == Action.DELETED else snapshot(expense, LOGGED)
    record(
        actor,
        Module.EXPENSES,
        action,
        expense,
        apartment=expense.apartment,
        label=expense.description,
        changes=diff(before, now),
        notify_others=notify_others,
    )


def _tell_others(expense: SharedExpense, author: User, today: date) -> None:
    """In-App only (spec: no e-mail spam), with the new head of the queue."""
    if expense.entry_type != Entry.PURCHASE:
        return
    apartment = expense.apartment
    state = summary(apartment, expense.billing_year, today)
    next_name = next((r["display_name"] for r in state["residents"] if r["is_next"]), "-")
    skip = cut_off(apartment) | {author.pk}
    for person in _people(apartment, reference_day(expense.billing_year, today)):
        if person.pk not in skip:
            notify(
                person,
                Notification.Event.EXPENSE_ADDED,
                {
                    "description": expense.description or "-",
                    "payer": expense.paid_by.display_name,
                    "amount": expense.amount,
                    "next_name": next_name,
                },
                apartment=apartment,
                related=expense,
                action_url=f"/apartments/{apartment.pk}/expenses",
            )


def _may_change(membership: Membership, user: User, expense: SharedExpense) -> None:
    if membership.can_manage(ApartmentModule.EXPENSES):
        return
    if expense.created_by_id != user.pk or expense.entry_type != Entry.PURCHASE:
        raise ApiError(403, "manager_required", "Only your own purchases can be changed")


def update_expense(
    membership: Membership, user: User, expense: SharedExpense, changes: dict[str, Any]
) -> SharedExpense:
    _may_change(membership, user, expense)
    if "paid_by_id" in changes and not membership.can_manage(ApartmentModule.EXPENSES):
        changes.pop("paid_by_id")
    before = snapshot(expense, LOGGED)
    for field, value in changes.items():
        setattr(expense, field, value)
    if expense.entry_type in (Entry.PURCHASE, Entry.ADJUSTMENT):
        _check_entry(membership, expense.entry_type, expense.amount)
    _check_payer(membership.apartment, expense.paid_by_id, expense.expense_date)
    with transaction.atomic():
        expense.save()
        _log(user, Action.UPDATED, expense, before)
    return expense


def delete_expense(membership: Membership, user: User, expense: SharedExpense) -> None:
    _may_change(membership, user, expense)
    with transaction.atomic():
        _log(user, Action.DELETED, expense, snapshot(expense, LOGGED))
        expense.delete()


def equalize_join(
    apartment: Apartment, actor: User, user_id: int, year: int, today: date
) -> SharedExpense:
    """A newcomer starts at the lowest sum of the others (spec: Jacek 150, Przemek 120 -> 120),
    so he does not make up for purchases from before he moved in. Once per person and year."""
    tenancy = (
        apartment.tenancies.filter(user_id=user_id)
        .select_related("user")
        .order_by("-start_date")
        .first()
    )
    if tenancy is None:
        raise ApiError(400, "not_a_resident", "The person has no stay in the apartment")
    exists = apartment.shared_expenses.filter(
        paid_by_id=user_id, billing_year=year, entry_type=Entry.JOIN_EQUALIZATION
    )
    if exists.exists():
        raise ApiError(409, "already_equalized", "The person is already equalized this year")
    day = reference_day(year, max(today, tenancy.start_date))
    others = [p for p in _people(apartment, day) if p.pk != user_id]
    amount = min(totals(apartment, year, others).values(), default=ZERO)
    try:
        with transaction.atomic():
            expense = SharedExpense.objects.create(
                apartment=apartment,
                paid_by=tenancy.user,
                expense_date=reference_day(year, tenancy.start_date),
                billing_year=year,
                amount=amount,
                description="Wyrównanie startowe / Join equalization",
                entry_type=Entry.JOIN_EQUALIZATION,
                created_by=actor,
            )
            _log(actor, Action.CREATED, expense, {})
            return expense
    except IntegrityError as exc:  # a parallel request was first (one per person and year)
        raise ApiError(409, "already_equalized", "The person is already equalized") from exc


def is_closed(apartment: Apartment, year: int) -> bool:
    """The differences of ``year`` are in the next one already."""
    return apartment.shared_expenses.filter(
        billing_year=year + 1, entry_type=Entry.YEAR_ROLLOVER
    ).exists()


def rollover_year(
    apartment: Apartment, actor: User | None, year: int, today: date
) -> list[SharedExpense]:
    """Close year N once it is over (its purchases still come until then): the residents of 31.12
    carry only what they spent above the minimum into N + 1, so the queue stays fair without
    growing sums forever. No ``actor``: the timer (``remind``), which tells people itself."""
    if today <= date(year, 12, 31):
        raise ApiError(400, "year_not_over", f"Year {year} can be closed from 1 January")
    people = _people(apartment, date(year, 12, 31))
    with transaction.atomic():
        Apartment.objects.select_for_update().filter(pk=apartment.pk).first()
        if is_closed(apartment, year):
            raise ApiError(409, "rollover_done", f"Year {year} has already been carried over")
        sums = totals(apartment, year, people)
        lowest = min(sums.values(), default=ZERO)
        carried = [
            SharedExpense.objects.create(
                apartment=apartment,
                paid_by=person,
                expense_date=date(year + 1, 1, 1),
                billing_year=year + 1,
                amount=sums[person.pk] - lowest,
                description=f"Przeniesienie z {year} / Carried over from {year}",
                entry_type=Entry.YEAR_ROLLOVER,
                created_by=actor or apartment.owner,
            )
            for person in people
            if sums[person.pk] > lowest
        ]
        if actor is None:
            Apartment.objects.filter(pk=apartment.pk).update(purchases_closed_year=year)
        for expense in carried:
            _log(actor, Action.CREATED, expense, {}, notify_others=False)
        if carried and actor:  # one notice for the whole year, not one per person
            notify_members(
                apartment,
                actor,
                "EXPENSES_ROLLOVER",
                lambda language: {"label": f"{year} → {year + 1}", "details": ""},
                day=today,
                action_url=f"/apartments/{apartment.pk}/expenses",
            )
        return carried


def remind(now: datetime, run: Reminders) -> None:
    """In January, from 08:00: first a reminder to add what is missing in the old year, from
    ``CLOSING_DAY`` on the year closes by itself. Only then: later, or after a break of the
    server, closing an old year would change a queue people already follow. Not in an apartment
    where the year was closed by hand, only one person lives, or nothing was written down before
    ``CLOSING_DAY``: somebody is only now copying the old year in, and nobody was told."""
    local = timezone.localtime(now)
    if local.month != 1 or local.hour < REMINDER_HOUR:
        return
    year = local.year - 1
    closing = date(local.year, 1, CLOSING_DAY)
    bought = SharedExpense.objects.filter(billing_year=year, created_at__date__lt=closing)
    apartments = (
        Apartment.objects.filter(pk__in=bought.values("apartment"), owner__demo=None)
        .exclude(kind=ApartmentKind.FAMILY)  # no queue there
        .exclude(purchases_closed_year__gte=year)
        .select_related("owner")
    )
    step = _ask_for_missing if local.day < CLOSING_DAY else _close
    for apartment in apartments:
        if not apartment.uses(ApartmentModule.EXPENSES) or is_closed(apartment, year):
            continue
        people = _people(apartment, date(year, 12, 31))
        if len(people) > 1:
            run.attempt(f"purchases {apartment.pk}", partial(step, apartment, people, year, now))


def _ask_for_missing(apartment: Apartment, people: list[User], year: int, now: datetime) -> int:
    waiting = []
    for person in people:
        told = last_notified(person, Notification.Event.EXPENSES_YEAR, apartment)
        if told is None or timezone.localtime(told).year <= year:
            waiting.append(person)
    return _tell_year(apartment, waiting, year, now, closed=False)


def _close(apartment: Apartment, people: list[User], year: int, now: datetime) -> int:
    carried = rollover_year(apartment, None, year, timezone.localtime(now).date())
    if not carried:  # the sums were equal: nothing has changed for anybody
        return 0
    everybody = {person.pk: person for person in [apartment.owner, *people]}
    return _tell_year(apartment, list(everybody.values()), year, now, closed=True)


def _tell_year(
    apartment: Apartment, people: list[User], year: int, now: datetime, *, closed: bool
) -> int:
    """To those with an account and access. By e-mail and the messengers only the reminder: after
    closing nobody has to do anything."""
    skip = cut_off(apartment)
    people = [p for p in people if p.has_account and p.is_active and p.pk not in skip]
    for person in people:
        notify(
            person,
            Notification.Event.EXPENSES_YEAR,
            {
                "closed": closed,
                "year": year,
                "next": year + 1,
                "last_day": CLOSING_DAY - 1,
                "apartment_name": apartment.name,
            },
            apartment=apartment,
            related=apartment,
            action_url=f"/apartments/{apartment.pk}/expenses",
            email=not closed,
            external=not closed,
            now=now,
        )
    return len(people)
