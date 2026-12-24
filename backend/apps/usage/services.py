"""Usage statistics (H9 of stage 10): recording the events of the browser and the summary the
superuser sees."""

from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from django.db.models import Count, Max, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.accounts.models import User
from apps.core.errors import ApiError
from apps.usage.models import UsageEvent
from apps.usage.schemas import EventIn

RETENTION = timedelta(days=180)
TOP = 20  # names per list
PEOPLE = 100  # the most recently active people
EVENTS_PER_DAY = 2000  # of one person: nobody clicks more, a script could fill the database


def record(user: User, events: list[EventIn]) -> int:
    if user.demo_id is not None:  # the statistics are about the real people (stage 14)
        return 0
    now = timezone.now()
    today = UsageEvent.objects.filter(user=user, created_at__gte=now - timedelta(days=1)).count()
    kept = events[: max(0, EVENTS_PER_DAY - today)]
    UsageEvent.objects.bulk_create(
        UsageEvent(user=user, kind=e.kind, name=e.name, route=e.route, created_at=now) for e in kept
    )
    return len(kept)


def require_superuser(user: User) -> None:
    if not user.is_superuser:
        raise ApiError(403, "superuser_only", "Only the administrator sees the statistics")


def _active(now: datetime, days: int) -> int:
    since = now - timedelta(days=days)
    return (
        UsageEvent.objects.filter(created_at__gte=since, user__isnull=False)
        .values("user")
        .distinct()
        .count()
    )


def _top(events: Any, kind: str) -> list[dict[str, Any]]:
    return list(
        events.filter(kind=kind)
        .values("name")
        .annotate(count=Count("id"))
        .order_by("-count", "name")[:TOP]
    )


def stats(days: int, now: datetime) -> dict[str, Any]:
    events = UsageEvent.objects.filter(created_at__gte=now - timedelta(days=days))
    per_day = (
        events.annotate(day=TruncDate("created_at", tzinfo=timezone.get_current_timezone()))
        .values("day")
        .annotate(events=Count("id"), users=Count("user", distinct=True))
        .order_by("day")
    )
    rows = list(
        events.filter(user__isnull=False)
        .values("user")
        .annotate(
            events=Count("id"),
            views=Count("id", filter=Q(kind=UsageEvent.EventKind.VIEW)),
            clicks=Count("id", filter=Q(kind=UsageEvent.EventKind.CLICK)),
            last_seen=Max("created_at"),
        )
        .order_by("-last_seen")[:PEOPLE]
    )
    ids = [row["user"] for row in rows]
    users = User.objects.in_bulk(ids)
    pages: dict[int, Counter[str]] = {i: Counter() for i in ids}
    for row in (
        events.filter(user__in=ids, kind=UsageEvent.EventKind.VIEW)
        .values("user", "name")
        .annotate(count=Count("id"))
    ):
        pages[row["user"]][row["name"]] = row["count"]
    people = [
        {
            "id": row["user"],
            "display_name": users[row["user"]].display_name,
            "email": None if users[row["user"]].removed_at else users[row["user"]].email,
            "events": row["events"],
            "views": row["views"],
            "clicks": row["clicks"],
            "last_seen": row["last_seen"],
            "top_page": pages[row["user"]].most_common(1)[0][0] if pages[row["user"]] else "",
        }
        for row in rows
    ]
    return {
        "days": days,
        "users_total": User.objects.filter(is_active=True, has_account=True, demo=None).count(),
        "active_1": _active(now, 1),
        "active_7": _active(now, 7),
        "active_30": _active(now, 30),
        "views": events.filter(kind=UsageEvent.EventKind.VIEW).count(),
        "clicks": events.filter(kind=UsageEvent.EventKind.CLICK).count(),
        "per_day": list(per_day),
        "pages": _top(events, UsageEvent.EventKind.VIEW),
        "actions": _top(events, UsageEvent.EventKind.CLICK),
        "people": people,
    }


def prune(now: datetime) -> int:
    deleted, _ = UsageEvent.objects.filter(created_at__lt=now - RETENTION).delete()
    return deleted
