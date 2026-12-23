"""The dashboard and the apartment list (R10, R11 of stage 8); amounts are Decimal (strings in
JSON), the fields of the other role are ``null``."""

from datetime import date
from decimal import Decimal

from ninja import Schema

from apps.apartments.models import ApartmentKind
from apps.audit.schemas import AuditOut
from apps.cleaning.schemas import AssignmentOut
from apps.maintenance.schemas import ItemOut
from apps.waste.schemas import PickupOut


class MonthCostOut(Schema):
    """The apartment's gross utilities of a month; ``cost`` ``null``: no published bill."""

    year: int
    month: int
    cost: Decimal | None


class DraftOut(Schema):
    id: int
    label: str


class UtilitiesTileOut(Schema):
    latest: MonthCostOut | None
    change_percent: Decimal | None
    series: list[MonthCostOut]
    draft: DraftOut | None


class OwnShareOut(Schema):
    billing_period_id: int
    label: str
    due_date: date | None
    remaining_amount: Decimal
    payment_status: str


class OpenShareOut(Schema):
    share_id: int
    label: str
    display_name: str
    color_hex: str
    due_date: date | None
    remaining_amount: Decimal


class PaymentsTileOut(Schema):
    """``own_*``: the user's own shares (he has a stay here); the rest: the owner's (or a
    manager's) view of the others' shares (``paid_count`` / ``share_count`` of the last
    published period; ``open``: the first of the ``open_count`` unpaid ones, the oldest term
    first)."""

    own_due: Decimal | None
    own_overdue_count: int | None
    own_next: OwnShareOut | None
    to_collect: Decimal | None
    paid_count: int | None
    share_count: int | None
    open_count: int | None
    open: list[OpenShareOut] | None


class RankOut(Schema):
    user_id: int
    display_name: str
    color_hex: str
    total: Decimal


class ExpensesTileOut(Schema):
    """``*_spent``: purchases only; ``next_user``: with his balance of the year in the queue."""

    billing_year: int
    year_spent: Decimal
    month_spent: Decimal
    next_user: RankOut | None


class WeekOut(Schema):
    week_start: date
    week_end: date
    planned: bool
    is_skipped: bool
    assignments: list[AssignmentOut]


class CleaningTileOut(Schema):
    has_duties: bool
    week: WeekOut
    unplanned_weeks: int
    current_done: int
    current_total: int
    my_next: AssignmentOut | None


class WasteDayOut(Schema):
    date: date
    pickups: list[PickupOut]


class WasteTileOut(Schema):
    """The next days of collection; ``ends_soon``: time to add the next timetable
    (``last_date`` ``null``: the calendar is empty)."""

    days: list[WasteDayOut]
    last_date: date | None
    ends_soon: bool


class DashboardOut(Schema):
    today: date
    utilities: UtilitiesTileOut
    payments: PaymentsTileOut
    expenses: ExpensesTileOut
    cleaning: CleaningTileOut
    maintenance: list[ItemOut]
    waste: WasteTileOut
    activity: list[AuditOut]


class NextCleaningOut(Schema):
    week_start: date
    assigned_date: date | None
    duty_name: str


class ApartmentCardOut(Schema):
    """One apartment in the switcher; ``amount``: to collect (owner) or to pay (resident),
    ``null`` where nobody pays (a family, bills switched off)."""

    id: int
    name: str
    address: str
    is_owner: bool
    kind: ApartmentKind
    role: str
    theme_preset: str
    residents_count: int | None
    amount: Decimal | None
    overdue: bool
    next_cleaning: NextCleaningOut | None
