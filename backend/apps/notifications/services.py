"""``notify()``: an In-App notification (and optionally an e-mail) in the recipient's language."""

import logging
from collections.abc import Callable
from datetime import datetime
from smtplib import SMTPException
from typing import Any

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Model
from django.template.loader import render_to_string
from django.utils import timezone, translation

from apps.accounts.models import User
from apps.apartments.models import Apartment
from apps.notifications.models import Notification

logger = logging.getLogger(__name__)
Event = Notification.Event
REMINDER_HOUR = 8  # daily reminders (payments, maintenance) go out from 08:00 local time


def _label(obj: Model) -> str:
    return obj._meta.label_lower


def notify(
    recipient: User,
    event: str,
    context: dict[str, Any],
    *,
    apartment: Apartment | None = None,
    related: Model | None = None,
    action_url: str = "",
    email: bool = False,
    now: datetime | None = None,
) -> Notification:
    """Render ``notifications/<event>.<language>.txt`` (first line = title) for the recipient,
    store it and, with ``email``, mail it. A failed mail is logged, the notification stays.
    ``now``: the time of a reminder run (default: now)."""
    language = recipient.preferred_language
    with translation.override(language):
        text = render_to_string(
            f"notifications/{event.lower()}.{language}.txt",
            {"app_name": settings.APP_NAME, "recipient": recipient, **context},
        )
    title, body = text.strip().split("\n", 1)
    notification = Notification.objects.create(
        recipient=recipient,
        apartment=apartment,
        event_type=event,
        title=" ".join(title.split())[:200],
        body=body.strip(),
        action_url=action_url,
        related_object_type=_label(related) if related is not None else "",
        related_object_id=related.pk if related is not None else None,
        created_at=now or timezone.now(),
    )
    if email and recipient.email.endswith(".invalid"):
        email = False  # reserved domain (seeded placeholders): never deliverable
    if email:
        link = f"\n\n{settings.SITE_URL}{action_url}" if action_url else ""
        try:
            send_mail(
                f"{settings.APP_NAME}: {notification.title}",
                notification.body + link + "\n",
                None,
                [recipient.email],
            )
        except (SMTPException, OSError):
            logger.exception("E-mail of notification %s failed", notification.pk)
        else:
            notification.email_sent = True
            notification.email_sent_at = timezone.now()
            notification.save(update_fields=["email_sent", "email_sent_at"])
    return notification


def last_notified(recipient: User, event: str, related: Model) -> datetime | None:
    """When the user last got this event about this object (reminders stay idempotent)."""
    found = (
        Notification.objects.filter(
            recipient=recipient,
            event_type=event,
            related_object_type=_label(related),
            related_object_id=related.pk,
        )
        .order_by("-created_at")
        .values_list("created_at", flat=True)
        .first()
    )
    return found


class Reminders:
    """Counts the reminders of a run; one failing item is logged and skipped, not fatal."""

    def __init__(self) -> None:
        self.sent = 0
        self.failed = 0

    def attempt(self, what: str, send: Callable[[], int]) -> None:
        try:
            self.sent += send()
        except Exception:  # one broken item must not stop the others
            self.failed += 1
            logger.exception("Reminder %s failed", what)
