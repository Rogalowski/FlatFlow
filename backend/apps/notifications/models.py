"""In-App notifications (the bell), rendered in the recipient's language when created."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    """One notification of one user; ``email_sent`` says whether it also went out by e-mail."""

    class Event(models.TextChoices):
        BILL_PUBLISHED = "BILL_PUBLISHED"
        BILL_CORRECTED = "BILL_CORRECTED"
        PAYMENT_RECORDED = "PAYMENT_RECORDED"
        PAYMENT_OVERDUE = "PAYMENT_OVERDUE"
        TARIFF_CHANGED = "TARIFF_CHANGED"
        EXPENSE_ADDED = "EXPENSE_ADDED"
        CLEANING_WEEK = "CLEANING_WEEK"
        CLEANING_DAY = "CLEANING_DAY"
        SWAP_REQUESTED = "SWAP_REQUESTED"
        SWAP_DECIDED = "SWAP_DECIDED"
        MAINTENANCE_DUE = "MAINTENANCE_DUE"
        WASTE_PICKUP = "WASTE_PICKUP"
        ACTIVITY = "ACTIVITY"
        OWNERSHIP_OFFERED = "OWNERSHIP_OFFERED"
        OWNERSHIP_DECIDED = "OWNERSHIP_DECIDED"
        PAYEE_CHANGED = "PAYEE_CHANGED"
        EXPENSES_YEAR = "EXPENSES_YEAR"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    apartment = models.ForeignKey(
        "apartments.Apartment", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    event_type = models.CharField(max_length=20, choices=Event.choices)
    title = models.CharField(max_length=200)
    body = models.TextField()
    action_url = models.CharField(max_length=300, blank=True)
    related_object_type = models.CharField(max_length=60, blank=True)
    related_object_id = models.PositiveBigIntegerField(null=True, blank=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    email_sent = models.BooleanField(default=False)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    # Settable (not auto_now_add): reminders run with a given "now" and read it back
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["recipient", "is_read"]),
            # Cursor pages of the bell and the full list (G3 of stage 6)
            models.Index(fields=["recipient", "-created_at", "-id"], name="notif_recipient_newest"),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} for {self.recipient_id}"


class Category(models.TextChoices):
    """What a notification is about, for the user's choice of channels (K1 of stage 7)."""

    BILLS = "BILLS"
    EXPENSES = "EXPENSES"
    CLEANING = "CLEANING"
    MAINTENANCE = "MAINTENANCE"
    WASTE = "WASTE"
    ACCOUNT = "ACCOUNT"


def all_categories() -> list[str]:
    return list(Category.values)


class NotificationSettings(models.Model):
    """The user's channels besides In-App (which is always on): the categories each one gets.
    No row = the defaults (every category). External channels carry only important events."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_settings"
    )
    email_categories = models.JSONField(default=all_categories)
    telegram_categories = models.JSONField(default=all_categories)
    whatsapp_categories = models.JSONField(default=all_categories)
    # Telegram (K3): the chat after "/start <code>"; the code only as SHA-256, for 15 minutes
    telegram_chat_id = models.CharField(max_length=32, blank=True)
    telegram_code_hash = models.CharField(max_length=64, blank=True, db_index=True)
    telegram_code_expires_at = models.DateTimeField(null=True, blank=True)
    # WhatsApp (K4): the number and the CallMeBot key encrypted together (``apps.core.crypto``);
    # the hint (last 3 digits) is what the API shows; the times of "send a test" (a limit)
    whatsapp_secret = models.TextField(blank=True)
    whatsapp_hint = models.CharField(max_length=3, blank=True)
    whatsapp_tests = models.JSONField(default=list, blank=True)

    class Meta:
        verbose_name_plural = "notification settings"

    def __str__(self) -> str:
        return f"Channels of {self.user_id}"


class NotificationDelivery(models.Model):
    """A notification waiting for (or sent to) Telegram or WhatsApp; ``deliver_notifications``
    sends it and retries after 1, 5 and 30 minutes (K2 of stage 7). ``last_error`` holds only
    an error code, never a URL or a key."""

    class Channel(models.TextChoices):
        TELEGRAM = "TELEGRAM"
        WHATSAPP = "WHATSAPP"

    class Status(models.TextChoices):
        PENDING = "PENDING"
        SENT = "SENT"
        FAILED = "FAILED"

    notification = models.ForeignKey(
        Notification, on_delete=models.CASCADE, related_name="deliveries"
    )
    channel = models.CharField(max_length=8, choices=Channel.choices)
    status = models.CharField(max_length=7, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    last_error = models.CharField(max_length=60, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name_plural = "notification deliveries"
        indexes = [models.Index(fields=["status", "next_attempt_at"])]

    def __str__(self) -> str:
        return f"{self.channel} {self.status} of {self.notification_id}"
