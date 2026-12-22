"""Recurring maintenance of an apartment (water filter, gas boiler, detectors...)."""

from django.db import models

from apps.apartments.models import Apartment


class MaintenanceItem(models.Model):
    """A task repeated every ``interval_days`` after ``last_done_date`` (no interval: a note)."""

    apartment = models.ForeignKey(
        Apartment, on_delete=models.CASCADE, related_name="maintenance_items"
    )
    name = models.CharField(max_length=120)
    last_done_date = models.DateField(null=True, blank=True)
    interval_days = models.PositiveIntegerField(null=True, blank=True)
    vendor_info = models.CharField(max_length=300, blank=True)
    purchase_url = models.URLField(max_length=500, blank=True)
    notify_email_enabled = models.BooleanField(default=True)
    last_notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self) -> str:
        return self.name
