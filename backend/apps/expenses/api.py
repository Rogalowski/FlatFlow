"""Shared purchases (``/api/apartments/{id}/expenses/``), separate from utilities."""

from typing import Any

from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from ninja import Router, Status

from apps.accounts.services import current_user
from apps.apartments.access import get_membership, require_manager
from apps.apartments.models import ApartmentModule
from apps.expenses import services
from apps.expenses.models import SharedExpense
from apps.expenses.schemas import (
    EqualizeIn,
    ExpenseIn,
    ExpenseOut,
    ExpensePatch,
    RolloverIn,
    SummaryOut,
    Year,
)

router = Router(tags=["expenses"])
PART = ApartmentModule.EXPENSES  # what a manager needs to change anything here
BASE = "/apartments/{apartment_id}/expenses"


@router.get(BASE + "/", response=list[ExpenseOut])
def list_expenses(
    request: HttpRequest, apartment_id: int, year: Year | None = None
) -> QuerySet[SharedExpense]:
    apartment = get_membership(current_user(request), apartment_id).apartment
    expenses = apartment.shared_expenses.select_related("paid_by")
    return expenses.filter(billing_year=year) if year else expenses


@router.post(BASE + "/", response={201: ExpenseOut})
def create_expense(
    request: HttpRequest, apartment_id: int, payload: ExpenseIn
) -> Status[SharedExpense]:
    user = current_user(request)
    membership = get_membership(user, apartment_id)
    return Status(201, services.add_expense(membership, user, payload, timezone.localdate()))


@router.get(BASE + "/summary/", response=SummaryOut)
def summary(request: HttpRequest, apartment_id: int, year: Year | None = None) -> dict[str, Any]:
    """Yearly sums of the residents and who buys next."""
    apartment = get_membership(current_user(request), apartment_id).apartment
    today = timezone.localdate()
    year = year or today.year
    found = services.summary(apartment, year, today, current_user(request).preferred_language)
    return found | {"closed": services.is_closed(apartment, year)}


@router.post(BASE + "/equalize-join/", response={201: ExpenseOut})
def equalize_join(
    request: HttpRequest, apartment_id: int, payload: EqualizeIn
) -> Status[SharedExpense]:
    """'Equalize to the lowest balance' for a new tenant."""
    user = current_user(request)
    apartment = require_manager(user, apartment_id, PART)
    today = timezone.localdate()
    year = payload.billing_year or today.year
    return Status(201, services.equalize_join(apartment, user, payload.user_id, year, today))


@router.post(BASE + "/rollover-year/", response={201: list[ExpenseOut]})
def rollover_year(
    request: HttpRequest, apartment_id: int, payload: RolloverIn
) -> Status[list[SharedExpense]]:
    """'Close the year and carry the differences over to the next one', once the year is over.
    From 6 January the timer does it by itself."""
    user = current_user(request)
    apartment = require_manager(user, apartment_id, PART)
    carried = services.rollover_year(apartment, user, payload.billing_year, timezone.localdate())
    return Status(201, carried)


@router.patch(BASE + "/{expense_id}/", response=ExpenseOut)
def update_expense(
    request: HttpRequest, apartment_id: int, expense_id: int, payload: ExpensePatch
) -> SharedExpense:
    user = current_user(request)
    membership = get_membership(user, apartment_id)
    expense = services.get_expense(membership.apartment, expense_id)
    return services.update_expense(membership, user, expense, payload.changes())


@router.delete(BASE + "/{expense_id}/", response={204: None})
def delete_expense(request: HttpRequest, apartment_id: int, expense_id: int) -> Status[None]:
    user = current_user(request)
    membership = get_membership(user, apartment_id)
    services.delete_expense(
        membership, user, services.get_expense(membership.apartment, expense_id)
    )
    return Status(204, None)
