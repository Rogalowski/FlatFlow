"""The notification bell: own notifications only (``/api/notifications/``)."""

from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from ninja import Router

from apps.accounts.services import current_user
from apps.notifications.models import Notification
from apps.notifications.schemas import MarkReadIn, MarkReadOut, NotificationOut

router = Router(tags=["notifications"])
LIMIT = 100


@router.get("/", response=list[NotificationOut])
def list_notifications(request: HttpRequest, unread_only: bool = False) -> QuerySet[Notification]:
    """The newest notifications of the user (at most 100)."""
    notifications = current_user(request).notifications.all()
    if unread_only:
        notifications = notifications.filter(is_read=False)
    return notifications[:LIMIT]


@router.post("/mark-read/", response=MarkReadOut)
def mark_read(request: HttpRequest, payload: MarkReadIn) -> dict[str, int]:
    notifications = current_user(request).notifications.filter(is_read=False)
    if payload.ids is not None:
        notifications = notifications.filter(pk__in=payload.ids)
    return {"updated": notifications.update(is_read=True, read_at=timezone.now())}
