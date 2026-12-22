from django.conf import settings
from django.db import models
from django.utils import timezone


class UsageEvent(models.Model):
    """One screen opened or one control clicked by a logged-in person (H9 of stage 10). Only
    names from the app's own vocabulary (route names, i18n keys of labels), never what was
    typed; ``user`` empty after the account was deleted. Kept 180 days (``prune_usage``)."""

    class EventKind(models.TextChoices):
        VIEW = "VIEW"
        CLICK = "CLICK"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    kind = models.CharField(max_length=5, choices=EventKind.choices)
    name = models.CharField(max_length=120)
    route = models.CharField(max_length=60, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "created_at"], name="usage_user_time")]

    def __str__(self) -> str:
        return f"{self.kind} {self.name} by {self.user_id}"
