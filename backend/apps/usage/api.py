"""Usage statistics (``/api/usage/``): every logged-in browser records, only the superuser reads."""

from typing import Any

from django.http import HttpRequest
from django.utils import timezone
from ninja import Router, Status

from apps.accounts.services import current_user
from apps.usage import services
from apps.usage.schemas import Days, EventsIn, StatsOut

router = Router(tags=["usage"])


@router.post("/events/", response={204: None})
def record_events(request: HttpRequest, payload: EventsIn) -> Status[None]:
    """Screens opened and controls clicked (names only, H9 of stage 10); over the daily limit of
    the person (``EVENTS_PER_DAY``) they are dropped."""
    services.record(current_user(request), payload.events)
    return Status(204, None)


@router.get("/stats/", response=StatsOut)
def usage_stats(request: HttpRequest, days: Days = 30) -> dict[str, Any]:
    """The summary of the last ``days`` days, for the superuser of the system."""
    services.require_superuser(current_user(request))
    return services.stats(days, timezone.now())
