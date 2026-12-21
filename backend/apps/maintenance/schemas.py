from datetime import date, datetime
from typing import Annotated, Any, ClassVar

from django.utils import timezone
from ninja import Schema
from pydantic import Field, HttpUrl, StringConstraints

from apps.core.schemas import PatchSchema
from apps.maintenance import services
from apps.maintenance.models import MaintenanceItem


def _text(max_length: int, min_length: int = 0) -> Any:
    return StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)


Name = Annotated[str, _text(120, 1)]
Vendor = Annotated[str, _text(300)]
Interval = Annotated[int, Field(ge=1, le=3650)]
Url = Annotated[HttpUrl, Field(max_length=500)]


class ItemIn(Schema):
    name: Name
    last_done_date: date | None = None
    interval_days: Interval | None = None
    vendor_info: Vendor = ""
    purchase_url: Url | None = None
    notify_email_enabled: bool = True


class ItemPatch(PatchSchema):
    NULLABLE: ClassVar[frozenset[str]] = frozenset(
        {"last_done_date", "interval_days", "purchase_url"}
    )

    name: Name | None = None
    last_done_date: date | None = None
    interval_days: Interval | None = None
    vendor_info: Vendor | None = None
    purchase_url: Url | None = None
    notify_email_enabled: bool | None = None


class MarkDoneIn(Schema):
    """``done_on`` omitted: today."""

    done_on: date | None = None


class ItemOut(Schema):
    id: int
    name: str
    last_done_date: date | None
    interval_days: int | None
    vendor_info: str
    purchase_url: str
    notify_email_enabled: bool
    last_notified_at: datetime | None
    next_due_date: date | None
    days_left: int | None
    state: str

    @staticmethod
    def resolve_next_due_date(obj: MaintenanceItem) -> date | None:
        return services.next_due(obj)

    @staticmethod
    def resolve_days_left(obj: MaintenanceItem) -> int | None:
        due = services.next_due(obj)
        return (due - timezone.localdate()).days if due else None

    @staticmethod
    def resolve_state(obj: MaintenanceItem) -> str:
        return services.state(obj, timezone.localdate())
