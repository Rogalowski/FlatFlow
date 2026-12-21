import re
from datetime import date, datetime
from typing import Annotated, Any, ClassVar

from ninja import Schema
from pydantic import AfterValidator, Field, StringConstraints

from apps.cleaning.models import (
    CleaningSwapRequest,
    CleaningTaskAssignment,
)
from apps.core.schemas import PatchSchema


def _color(value: str) -> str:
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        raise ValueError("expected a color like #2D6A4F")
    return value.upper()


def _text(max_length: int, min_length: int = 0) -> Any:
    return StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)


Name = Annotated[str, _text(80, 1)]
Note = Annotated[str, _text(200)]
Color = Annotated[str, AfterValidator(_color)]
SortOrder = Annotated[int, Field(ge=0, le=1000)]


class DutyIn(Schema):
    name: Name
    description: Annotated[str, _text(2000)] = ""
    color_hex: Color = "#2D6A4F"
    icon: Annotated[str, _text(40)] = ""
    is_default: bool = False
    sort_order: SortOrder = 0
    is_active: bool = True


class DutyPatch(PatchSchema):
    name: Name | None = None
    description: Annotated[str, _text(2000)] | None = None
    color_hex: Color | None = None
    icon: Annotated[str, _text(40)] | None = None
    is_default: bool | None = None
    sort_order: SortOrder | None = None
    is_active: bool | None = None


class DutyOut(Schema):
    id: int
    name: str
    description: str
    color_hex: str
    icon: str
    is_default: bool
    sort_order: int
    is_active: bool


class SlotIn(Schema):
    """``week_start`` must be a Monday."""

    week_start: date
    is_skipped: bool = False
    note: Note = ""


class SlotPatch(PatchSchema):
    is_skipped: bool | None = None
    note: Note | None = None


class PersonOut(Schema):
    id: int
    display_name: str
    color_hex: str


class AssignmentIn(Schema):
    """``assigned_date`` omitted: the whole week."""

    duty_type_id: int
    assigned_date: date | None = None
    user_ids: Annotated[list[int], Field(min_length=1)]
    note: Note = ""


class AssignmentPatch(PatchSchema):
    NULLABLE: ClassVar[frozenset[str]] = frozenset({"assigned_date"})

    duty_type_id: int | None = None
    assigned_date: date | None = None
    user_ids: Annotated[list[int], Field(min_length=1)] | None = None
    note: Note | None = None


class StatusIn(Schema):
    status: CleaningTaskAssignment.Status


class AssignmentOut(Schema):
    id: int
    schedule_slot_id: int
    week_start: date
    duty_type_id: int
    duty_name: str
    color_hex: str
    assigned_date: date | None
    users: list[PersonOut]
    status: str
    completed_by_id: int | None
    completed_at: datetime | None
    note: str

    @staticmethod
    def resolve_week_start(obj: CleaningTaskAssignment) -> date:
        return obj.schedule_slot.week_start

    @staticmethod
    def resolve_duty_name(obj: CleaningTaskAssignment) -> str:
        return obj.duty_type.name

    @staticmethod
    def resolve_color_hex(obj: CleaningTaskAssignment) -> str:
        return obj.duty_type.color_hex

    @staticmethod
    def resolve_users(obj: CleaningTaskAssignment) -> list[Any]:
        return list(obj.assigned_users.all())


class SlotOut(Schema):
    id: int
    week_start: date
    week_end: date
    iso_year: int
    iso_week: int
    is_skipped: bool
    note: str
    assignments: list[AssignmentOut]


class RotationIn(Schema):
    """``weeks`` weeks from ``week_start`` (a Monday), ``people_per_week`` people in turn from
    ``user_ids`` (default: the residents of the first week, longest stay first)."""

    week_start: date
    weeks: Annotated[int, Field(ge=1, le=60)]
    duty_type_id: int
    people_per_week: Annotated[int, Field(ge=1, le=10)] = 1
    user_ids: list[int] | None = None


class SwapIn(Schema):
    """``target_assignment_id``: a duty of the target given in exchange (optional)."""

    source_assignment_id: int
    target_user_id: int
    target_assignment_id: int | None = None
    message: Annotated[str, _text(300)] = ""


class RespondIn(Schema):
    accept: bool


class SwapOut(Schema):
    id: int
    apartment_id: int
    requester: PersonOut
    target_user: PersonOut
    source_assignment_id: int
    target_assignment_id: int | None
    status: str
    message: str
    created_at: datetime
    responded_at: datetime | None

    @staticmethod
    def resolve_requester(obj: CleaningSwapRequest) -> Any:
        return obj.requester

    @staticmethod
    def resolve_target_user(obj: CleaningSwapRequest) -> Any:
        return obj.target_user
