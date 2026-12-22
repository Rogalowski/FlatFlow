from datetime import date, datetime
from typing import Annotated

from ninja import Schema
from pydantic import Field, StringConstraints

from apps.usage.models import UsageEvent

# The app's own words only: route names and i18n keys (H9 of stage 10), nothing typed
Name = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{1,120}$")]
Route = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{0,60}$")]
Days = Annotated[int, Field(ge=1, le=365)]


class EventIn(Schema):
    kind: UsageEvent.EventKind
    name: Name
    route: Route = ""


class EventsIn(Schema):
    """A batch from the browser (sent every few seconds and when the tab is hidden)."""

    events: Annotated[list[EventIn], Field(min_length=1, max_length=50)]


class CountOut(Schema):
    name: str
    count: int


class DayOut(Schema):
    day: date
    events: int
    users: int


class PersonStatOut(Schema):
    id: int
    display_name: str
    email: str | None
    events: int
    views: int
    clicks: int
    last_seen: datetime
    top_page: str


class StatsOut(Schema):
    """``active_*``: people with any event in the last 1 / 7 / 30 days; the rest over ``days``."""

    days: int
    users_total: int
    active_1: int
    active_7: int
    active_30: int
    views: int
    clicks: int
    per_day: list[DayOut]
    pages: list[CountOut]
    actions: list[CountOut]
    people: list[PersonStatOut]
