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
        indexes = [models.Index(fields=["recipient", "is_read"])]

    def __str__(self) -> str:
        return f"{self.event_type} for {self.recipient_id}"
