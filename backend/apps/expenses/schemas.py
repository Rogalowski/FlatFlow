from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, ClassVar

from ninja import Schema
from pydantic import Field, StringConstraints

from apps.accounts.naming import person_name, viewer_language
from apps.core.schemas import PatchSchema
from apps.expenses.models import SharedExpense

Amount = Annotated[Decimal, Field(max_digits=10, decimal_places=2)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Year = Annotated[int, Field(ge=2000, le=2100)]


class ExpenseIn(Schema):
    """A purchase (or, for the owner, an adjustment). ``paid_by_id`` and ``billing_year``
    omitted: the author and the year of ``expense_date``."""

    expense_date: date
    amount: Amount
    description: Description = ""
    paid_by_id: int | None = None
    billing_year: Year | None = None
    entry_type: SharedExpense.EntryType = SharedExpense.EntryType.PURCHASE


class ExpensePatch(PatchSchema):
    NULLABLE: ClassVar[frozenset[str]] = frozenset()

    expense_date: date | None = None
    amount: Amount | None = None
    description: Description | None = None
    paid_by_id: int | None = None
    billing_year: Year | None = None


class ExpenseOut(Schema):
    id: int
    paid_by_id: int
    paid_by_name: str
    paid_by_color: str
    expense_date: date
    billing_year: int
    amount: Decimal
    description: str
    entry_type: str
    created_by_id: int
    created_at: datetime

    @staticmethod
    def resolve_paid_by_name(obj: SharedExpense, context: dict[str, Any]) -> str:
        return person_name(obj.paid_by, viewer_language(context))

    @staticmethod
    def resolve_paid_by_color(obj: SharedExpense) -> str:
        return obj.paid_by.color_hex


class BalanceOut(Schema):
    user_id: int
    display_name: str
    color_hex: str
    total: Decimal
    is_next: bool


class SummaryOut(Schema):
    """Yearly sums of the residents; the one with the lowest sum buys next. ``closed``: its
    differences are in the next year already."""

    billing_year: int
    closed: bool
    total: Decimal
    next_user_id: int | None
    residents: list[BalanceOut]


class EqualizeIn(Schema):
    user_id: int
    billing_year: Year | None = None


class RolloverIn(Schema):
    billing_year: Year
