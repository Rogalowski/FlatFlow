"""The change log of an apartment (G4 of stage 6): who changed what, when, from what to what."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class AuditEntry(models.Model):
    """One change of one object. ``changes`` maps a field to ``[old, new]`` (JSON values;
    Decimal and dates as strings; ``null`` for "none"); people are kept as ids and named when
    read. The object may be gone: ``object_label`` is its description at the time. No ``actor``:
    the app did it by itself (closing a year of purchases)."""

    class Module(models.TextChoices):
        EXPENSES = "EXPENSES"
        MAINTENANCE = "MAINTENANCE"

    class Action(models.TextChoices):
        CREATED = "CREATED"
        UPDATED = "UPDATED"
        DELETED = "DELETED"
        DONE = "DONE"

    apartment = models.ForeignKey(
        "apartments.Apartment", on_delete=models.CASCADE, related_name="audit_entries"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"
    )
    module = models.CharField(max_length=12, choices=Module.choices)
    action = models.CharField(max_length=12, choices=Action.choices)
    object_type = models.CharField(max_length=60)
    object_id = models.PositiveBigIntegerField()
    object_label = models.CharField(max_length=200, blank=True)
    changes = models.JSONField(default=dict)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "audit entries"
        indexes = [
            models.Index(
                fields=["apartment", "module", "-created_at", "-id"], name="audit_apartment_newest"
            )
        ]

    def __str__(self) -> str:
        return f"{self.action} {self.object_type} {self.object_id}"
