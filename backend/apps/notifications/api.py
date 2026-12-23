"""The notification bell: own notifications only (``/api/notifications/``)."""

from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from ninja import Router, Status

from apps.accounts.services import client_ip, current_user, refuse_demo
from apps.core.pagination import newest_first
from apps.notifications import services
from apps.notifications.models import Notification, NotificationSettings
from apps.notifications.schemas import (
    ChannelsOut,
    ChannelsPatch,
    LinkOut,
    MarkReadIn,
    MarkReadOut,
    NotificationOut,
    WhatsAppIn,
)

router = Router(tags=["notifications"])


@router.get("/", response=list[NotificationOut])
@newest_first()
def list_notifications(request: HttpRequest, unread_only: bool = False) -> QuerySet[Notification]:
    """The user's notifications, newest first, in pages (the bell asks for ``page_size=5``)."""
    notifications = current_user(request).notifications.all()
    if unread_only:
        notifications = notifications.filter(is_read=False)
    return notifications


@router.post("/mark-read/", response=MarkReadOut)
def mark_read(request: HttpRequest, payload: MarkReadIn) -> dict[str, int]:
    notifications = current_user(request).notifications.filter(is_read=False)
    if payload.ids is not None:
        notifications = notifications.filter(pk__in=payload.ids)
    return {"updated": notifications.update(is_read=True, read_at=timezone.now())}


@router.get("/settings/", response=ChannelsOut)
def get_channels(request: HttpRequest) -> NotificationSettings:
    """The user's channels and categories (K1 of stage 7)."""
    return services.channels_of(current_user(request))


@router.patch("/settings/", response=ChannelsOut)
def update_channels(request: HttpRequest, payload: ChannelsPatch) -> NotificationSettings:
    channels = services.channels_of(current_user(request))
    for field, value in payload.changes().items():
        setattr(channels, field, sorted(set(value)))
    channels.save()
    return channels


@router.post("/telegram/link/", response=LinkOut)
def telegram_link(request: HttpRequest) -> dict[str, str]:
    """A one-time link to the bot (15 minutes): "Start" there connects the chat (K3)."""
    user = current_user(request)
    refuse_demo(user)
    return {"url": services.telegram_link(user, timezone.now())}


@router.post("/telegram/check/", response=ChannelsOut)
def telegram_check(request: HttpRequest) -> NotificationSettings:
    """Read the bot's new messages now (the timer does it every minute) and say the state."""
    return services.check_telegram(current_user(request), timezone.now(), client_ip(request))


@router.delete("/telegram/", response=ChannelsOut)
def telegram_disconnect(request: HttpRequest) -> NotificationSettings:
    channels = services.channels_of(current_user(request))
    if channels.pk:
        channels.telegram_chat_id = ""
        channels.save(update_fields=["telegram_chat_id"])
    return channels


@router.put("/whatsapp/", response=ChannelsOut)
def whatsapp_save(request: HttpRequest, payload: WhatsAppIn) -> NotificationSettings:
    """The number and the CallMeBot key, encrypted; never returned (K4)."""
    user = current_user(request)
    refuse_demo(user)
    return services.save_whatsapp(user, payload.phone, payload.apikey)


@router.post("/whatsapp/test/", response={204: None})
def whatsapp_test(request: HttpRequest) -> Status[None]:
    services.send_whatsapp_test(current_user(request), timezone.now())
    return Status(204, None)


@router.delete("/whatsapp/", response=ChannelsOut)
def whatsapp_disconnect(request: HttpRequest) -> NotificationSettings:
    channels = services.channels_of(current_user(request))
    if channels.pk:
        channels.whatsapp_secret = channels.whatsapp_hint = ""
        channels.save(update_fields=["whatsapp_secret", "whatsapp_hint"])
    return channels
