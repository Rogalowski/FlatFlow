"""``notify()``: an In-App notification (and optionally an e-mail) in the recipient's language."""

import hashlib
import json
import logging
import secrets
from collections.abc import Callable
from datetime import date, datetime, timedelta
from smtplib import SMTPException
from typing import Any

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Model, Q
from django.template.loader import render_to_string
from django.utils import timezone, translation

from apps.accounts.models import User
from apps.accounts.services import check_rate_limit
from apps.apartments.models import Apartment
from apps.core import crypto
from apps.core.errors import ApiError
from apps.notifications import telegram, whatsapp
from apps.notifications.models import (
    Category,
    Notification,
    NotificationDelivery,
    NotificationSettings,
)

logger = logging.getLogger(__name__)
Event = Notification.Event
REMINDER_HOUR = 8  # daily reminders (payments, maintenance) go out from 08:00 local time

# Event -> (category, important). Only important events leave the app on e-mail, Telegram or
# WhatsApp, each when the user keeps the category on for that channel (K1 of stage 7)
EVENTS: dict[str, tuple[str, bool]] = {
    Event.BILL_PUBLISHED: (Category.BILLS, True),
    Event.BILL_CORRECTED: (Category.BILLS, True),
    Event.PAYMENT_RECORDED: (Category.BILLS, False),
    Event.PAYMENT_OVERDUE: (Category.BILLS, True),
    Event.TARIFF_CHANGED: (Category.BILLS, False),
    Event.EXPENSE_ADDED: (Category.EXPENSES, False),
    Event.CLEANING_WEEK: (Category.CLEANING, True),
    Event.CLEANING_DAY: (Category.CLEANING, True),
    Event.SWAP_REQUESTED: (Category.CLEANING, True),
    Event.SWAP_DECIDED: (Category.CLEANING, True),
    Event.MAINTENANCE_DUE: (Category.MAINTENANCE, True),
    Event.WASTE_PICKUP: (Category.WASTE, True),
    Event.ACTIVITY: (Category.ACCOUNT, False),
    Event.OWNERSHIP_OFFERED: (Category.ACCOUNT, True),
    Event.OWNERSHIP_DECIDED: (Category.ACCOUNT, True),
    Event.PAYEE_CHANGED: (Category.BILLS, True),
    Event.EXPENSES_YEAR: (Category.EXPENSES, True),
}


def channels_of(user: User) -> NotificationSettings:
    """The user's settings, or the unsaved defaults."""
    found = NotificationSettings.objects.filter(user=user).first()
    return found or NotificationSettings(user=user)


def wants(channels: NotificationSettings, channel: str, event: str) -> bool:
    """Does ``channel`` (email / telegram / whatsapp) carry ``event`` for this user?"""
    category, important = EVENTS.get(event, (Category.ACCOUNT, False))
    chosen: list[str] = getattr(channels, f"{channel}_categories")
    return important and category in chosen


def _queue(notification: Notification, channels: NotificationSettings) -> None:
    """Telegram / WhatsApp rows for ``deliver_notifications`` (K2): connected and wanted."""
    event = notification.event_type
    if telegram.enabled() and channels.telegram_chat_id and wants(channels, "telegram", event):
        NotificationDelivery.objects.create(
            notification=notification, channel=NotificationDelivery.Channel.TELEGRAM
        )
    if channels.whatsapp_secret and wants(channels, "whatsapp", event):
        NotificationDelivery.objects.create(
            notification=notification, channel=NotificationDelivery.Channel.WHATSAPP
        )


# Retries of a failed delivery: after 1, 5 and 30 minutes, then FAILED (4 attempts)
BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30))
CONNECTED = {
    "pl": "Połączono z aplikacją {app}. Ważne powiadomienia będą przychodzić tutaj.",
    "en": "Connected to {app}. Important notifications will come here.",
}


def message_of(notification: Notification) -> str:
    """The text for a messenger: title, body and the link into the app."""
    link = f"\n\n{settings.SITE_URL}{notification.action_url}" if notification.action_url else ""
    return f"{notification.title}\n\n{notification.body}{link}".strip()


def deliver_due(now: datetime) -> tuple[int, int]:
    """Send the waiting deliveries whose time has come, oldest first; returns (sent, failed for
    good). The timer runs one ``deliver_notifications`` at a time (oneshot service), so no row
    is taken twice. Any error of one row is that row's failed attempt, never the run's end."""
    sent = failed = 0
    due = (
        NotificationDelivery.objects.filter(
            status=NotificationDelivery.Status.PENDING, next_attempt_at__lte=now
        )
        .select_related("notification__recipient")
        .order_by("next_attempt_at", "id")[:200]
    )
    for delivery in due:
        delivery.attempts += 1
        try:
            _send(delivery)
        except Exception as exc:  # only the type is logged, never a URL or a key
            error = (
                exc
                if isinstance(exc, telegram.DeliveryError)
                else telegram.DeliveryError(f"error_{type(exc).__name__}"[:60])
            )
            delivery.last_error = error.code[:60]
            if error.permanent or delivery.attempts > len(BACKOFF):
                delivery.status = NotificationDelivery.Status.FAILED
                failed += 1
                if error.permanent:
                    _disconnect(delivery)
            else:
                delivery.next_attempt_at = now + BACKOFF[delivery.attempts - 1]
            logger.warning("Delivery %s failed: %s", delivery.pk, error.code)
        else:
            delivery.status = NotificationDelivery.Status.SENT
            delivery.sent_at = now
            sent += 1
        delivery.save()
    return sent, failed


def _send(delivery: NotificationDelivery) -> None:
    """Server configuration missing = try later (``telegram_disabled``, ``encryption_disabled``);
    a channel the user no longer has = permanent."""
    channels = channels_of(delivery.notification.recipient)
    text = message_of(delivery.notification)
    if delivery.channel == NotificationDelivery.Channel.TELEGRAM:
        if not telegram.enabled():
            raise telegram.DeliveryError("telegram_disabled")
        if not channels.telegram_chat_id:
            raise telegram.DeliveryError("telegram_not_connected", permanent=True)
        telegram.send(channels.telegram_chat_id, text)
    else:
        phone, apikey = _whatsapp_secret(channels)
        whatsapp.send(phone, apikey, text)


def _whatsapp_secret(channels: NotificationSettings) -> tuple[str, str]:
    if not channels.whatsapp_secret:
        raise telegram.DeliveryError("whatsapp_not_connected", permanent=True)
    try:
        secret = json.loads(crypto.decrypt(channels.whatsapp_secret))
        return str(secret["phone"]), str(secret["apikey"])
    except ApiError:  # FIELD_ENCRYPTION_KEYS missing on the server: not the user's fault
        raise telegram.DeliveryError("encryption_disabled") from None
    except crypto.SecretError, ValueError, KeyError, TypeError:
        raise telegram.DeliveryError("whatsapp_key_lost", permanent=True) from None


def _disconnect(delivery: NotificationDelivery) -> None:
    """The user blocked the bot, the chat is gone or the key is refused: stop that channel."""
    channels = channels_of(delivery.notification.recipient)
    if not channels.pk:
        return
    if delivery.channel == NotificationDelivery.Channel.TELEGRAM:
        channels.telegram_chat_id = ""
        channels.save(update_fields=["telegram_chat_id"])
    else:
        channels.whatsapp_secret = channels.whatsapp_hint = ""
        channels.save(update_fields=["whatsapp_secret", "whatsapp_hint"])


# --- WhatsApp through CallMeBot (K4 of stage 7) ------------------------------------------

WHATSAPP_TESTS = 3  # "send a test" per WHATSAPP_TEST_WINDOW
WHATSAPP_TEST_WINDOW = timedelta(minutes=10)
WHATSAPP_TEST = {
    "pl": "{app}: wiadomość testowa. Powiadomienia na WhatsApp działają.",
    "en": "{app}: a test message. WhatsApp notifications work.",
}


def save_whatsapp(user: User, phone: str, apikey: str) -> NotificationSettings:
    """Keep the number and the key encrypted together; the API shows the last 3 digits only."""
    channels = channels_of(user)
    channels.whatsapp_secret = crypto.encrypt(json.dumps({"phone": phone, "apikey": apikey}))
    channels.whatsapp_hint = phone[-3:]
    channels.save()
    return channels


def send_whatsapp_test(user: User, now: datetime) -> None:
    """Send a test now (at most 3 in 10 minutes), synchronously: the user sees the result."""
    channels = channels_of(user)
    recent = [
        moment
        for moment in channels.whatsapp_tests
        if datetime.fromisoformat(moment) > now - WHATSAPP_TEST_WINDOW
    ]
    if len(recent) >= WHATSAPP_TESTS:
        raise ApiError(429, "rate_limited", "Too many test messages, try again later")
    phone, apikey = _whatsapp_secret_or_400(channels)
    channels.whatsapp_tests = [*recent, now.isoformat()]
    channels.save(update_fields=["whatsapp_tests"])
    text = WHATSAPP_TEST.get(user.preferred_language, WHATSAPP_TEST["pl"])
    try:
        whatsapp.send(phone, apikey, text.format(app=settings.APP_NAME))
    except telegram.DeliveryError as exc:
        logger.warning("WhatsApp test of user %s failed: %s", user.pk, exc.code)
        raise ApiError(502, "whatsapp_failed", f"CallMeBot refused: {exc.code}") from None


def _whatsapp_secret_or_400(channels: NotificationSettings) -> tuple[str, str]:
    try:
        return _whatsapp_secret(channels)
    except telegram.DeliveryError as exc:
        if not exc.permanent:
            raise ApiError(
                503, "encryption_disabled", "FIELD_ENCRYPTION_KEYS is missing or invalid"
            ) from exc
        raise ApiError(400, "whatsapp_not_connected", "Save the number and key first") from exc


# --- Telegram link (K3 of stage 7) ---------------------------------------------------------


def telegram_link(user: User, now: datetime) -> str:
    """A one-time ``/start`` code (15 minutes, a new one replaces the old) and the bot link."""
    if not telegram.enabled():
        raise ApiError(503, "telegram_disabled", "Telegram is not configured on this server")
    code = secrets.token_urlsafe(24)
    channels = channels_of(user)
    channels.telegram_code_hash = hashlib.sha256(code.encode()).hexdigest()
    channels.telegram_code_expires_at = now + TELEGRAM_CODE_TTL
    channels.save()
    return telegram.link(code)


TELEGRAM_CODE_TTL = timedelta(minutes=15)


def check_telegram(user: User, now: datetime, ip: str) -> NotificationSettings:
    """The "check" button: one page of the bot's messages now, only while the user's code is
    valid (otherwise there is nothing of his to read), and at most 3 times in 10 minutes (each
    call waits for Telegram; the timer links the chat within a minute anyway)."""
    channels = channels_of(user)
    expires = channels.telegram_code_expires_at
    if not (channels.telegram_code_hash and expires and expires > now):
        return channels
    check_rate_limit(f"telegram:{user.pk}", ip)
    try:
        read_telegram(now, pages=1)
    except telegram.DeliveryError as exc:
        logger.warning("Telegram check failed: %s", exc.code)
        raise ApiError(503, "telegram_unavailable", "Telegram did not answer") from None
    return channels_of(user)


def read_telegram(now: datetime, pages: int = 10) -> int:
    """Read the bot's messages: ``/start <code>`` in a private chat connects it to the code's
    user and the bot answers in his language. Unknown or expired codes are ignored. Returns the
    links made. Each call with ``offset`` confirms the pages before it (Telegram drops them)."""
    if not telegram.enabled():
        return 0
    linked, offset = 0, None
    for _ in range(pages):  # at most ``pages`` pages of 100 messages a run
        batch = telegram.updates(offset)
        if not batch:
            break
        for update in batch:
            linked += _link_chat(update, now)
        offset = max(int(u["update_id"]) for u in batch) + 1
    else:
        if offset is not None:
            telegram.updates(offset)  # the last page read is not confirmed yet
    return linked


def _link_chat(update: dict[str, Any], now: datetime) -> int:
    message = update.get("message") or {}
    text = str(message.get("text") or "")
    chat = message.get("chat") or {}
    if not text.startswith("/start ") or chat.get("id") is None or chat.get("type") != "private":
        return 0
    chat_id = chat["id"]
    code = text.removeprefix("/start ").strip()
    channels = (
        NotificationSettings.objects.select_related("user")
        .filter(
            telegram_code_hash=hashlib.sha256(code.encode()).hexdigest(),
            telegram_code_expires_at__gt=now,
        )
        .first()
    )
    if channels is None:
        return 0
    channels.telegram_chat_id = str(chat_id)
    channels.telegram_code_hash = ""
    channels.telegram_code_expires_at = None
    channels.save()
    language = channels.user.preferred_language
    try:
        telegram.send(
            str(chat_id), CONNECTED.get(language, CONNECTED["pl"]).format(app=settings.APP_NAME)
        )
    except telegram.DeliveryError as exc:
        logger.warning("Telegram greeting failed: %s", exc.code)
    return 1


def _label(obj: Model) -> str:
    return obj._meta.label_lower


def notify(
    recipient: User,
    event: str,
    context: dict[str, Any] | Callable[[str], dict[str, Any]],
    *,
    apartment: Apartment | None = None,
    related: Model | None = None,
    action_url: str = "",
    email: bool = False,
    external: bool = True,
    obligatory: bool = False,
    now: datetime | None = None,
) -> Notification:
    """Render ``notifications/<event>.<language>.txt`` (first line = title) for the recipient,
    store it and, with ``email``, mail it. A failed mail is logged, the notification stays.
    An important event also waits for Telegram / WhatsApp when the user has them on for its
    category (``external=False``: not for this one, e.g. a maintenance item without alerts).
    ``obligatory``: a warning about the account itself, mailed also with its category off.
    ``context``: the template values, or a function of the language making them (texts built
    in Python). ``now``: the time of a reminder run (default: now)."""
    language = recipient.preferred_language
    with translation.override(language):
        values = context(language) if callable(context) else context
        text = render_to_string(
            f"notifications/{event.lower()}.{language}.txt",
            {"app_name": settings.APP_NAME, "recipient": recipient, **values},
        )
    title, _, body = text.strip().partition("\n")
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
    channels = channels_of(recipient)
    if external:
        _queue(notification, channels)
    if email and recipient.email.endswith(".invalid"):
        email = False  # reserved domain (seeded placeholders): never deliverable
    if email and not obligatory and not wants(channels, "email", event):
        email = False  # the user turned this category off for e-mail
    if email:
        link = f"\n\n{settings.SITE_URL}{action_url}" if action_url else ""
        try:
            send_mail(
                f"{settings.APP_NAME}: {notification.title}",
                notification.body + link + "\n",
                None,
                [recipient.email],
            )
        except SMTPException, OSError:
            logger.exception("E-mail of notification %s failed", notification.pk)
        else:
            notification.email_sent = True
            notification.email_sent_at = timezone.now()
            notification.save(update_fields=["email_sent", "email_sent_at"])
    return notification


def members(apartment: Apartment, day: date) -> list[User]:
    """The owner and everybody with a stay covering ``day`` that is not cut off
    (``access_revoked``: they lose the apartment at once), each once."""
    living = Q(
        tenancies__apartment=apartment,
        tenancies__start_date__lte=day,
        tenancies__access_revoked=False,
    ) & (Q(tenancies__end_date__isnull=True) | Q(tenancies__end_date__gte=day))
    return list(
        User.objects.filter(Q(owned_apartments=apartment) | living)
        .filter(is_active=True)
        .distinct()
        .order_by("pk")
    )


def notify_members(
    apartment: Apartment,
    actor: User,
    kind: str,
    context: Callable[[str], dict[str, Any]],
    *,
    day: date,
    related: Model | None = None,
    action_url: str = "",
    subject: User | None = None,
) -> int:
    """``ACTIVITY`` (In-App only, G5 of stage 6): what ``actor`` did, to the owner and the
    residents of ``day`` but the actor (and the ``subject`` of a "new resident"). ``kind`` picks
    the sentence of the template (``EXPENSES_UPDATED``, ``CLEANING_DONE``...);
    ``context(language)`` gives ``label`` and ``details``. Returns the number of people told."""
    skip = {actor.pk, subject.pk if subject else None}
    people = [p for p in members(apartment, day) if p.pk not in skip]
    for person in people:
        notify(
            person,
            Event.ACTIVITY,
            lambda language: {"actor": actor.display_name, "kind": kind, **context(language)},
            apartment=apartment,
            related=related,
            action_url=action_url,
        )
    return len(people)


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
