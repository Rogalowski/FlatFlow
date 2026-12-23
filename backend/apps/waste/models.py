"""Waste collection (stage 13): the days the municipality takes each kind of waste."""

from django.db import models

from apps.apartments.models import Apartment


class WasteFraction(models.TextChoices):
    """The kinds of the Polish sorting system; ``OTHER`` has a name of its own (``label``)."""

    MIXED = "MIXED"
    PLASTIC = "PLASTIC"
    PAPER = "PAPER"
    GLASS = "GLASS"
    BIO = "BIO"
    ASH = "ASH"
    BULKY = "BULKY"
    OTHER = "OTHER"


class WastePickup(models.Model):
    """One collection of one kind on one day. The dates are stored, not a rule ("every two
    weeks"): a collection moved by a public holiday is a change of one row."""

    apartment = models.ForeignKey(Apartment, on_delete=models.CASCADE, related_name="waste_pickups")
    fraction = models.CharField(max_length=7, choices=WasteFraction.choices)
    label = models.CharField(max_length=80, blank=True)
    date = models.DateField()
    last_notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["date", "fraction", "label", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["apartment", "date", "fraction", "label"], name="waste_pickup_once_a_day"
            )
        ]

    def __str__(self) -> str:
        return f"{self.label or self.fraction} {self.date}"
