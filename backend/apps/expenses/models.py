"""Shared household purchases: a list separate from utilities, deciding whose turn it is to buy."""

from django.conf import settings
from django.db import models

from apps.apartments.models import Apartment


class SharedExpense(models.Model):
    """One entry of a billing year: a purchase, a join equalization, a year rollover or an
    adjustment. The resident with the lowest yearly sum buys next."""

    class EntryType(models.TextChoices):
        PURCHASE = "PURCHASE"
        JOIN_EQUALIZATION = "JOIN_EQUALIZATION"
        YEAR_ROLLOVER = "YEAR_ROLLOVER"
        ADJUSTMENT = "ADJUSTMENT"

    apartment = models.ForeignKey(
        Apartment, on_delete=models.PROTECT, related_name="shared_expenses"
    )
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    expense_date = models.DateField()
    billing_year = models.PositiveSmallIntegerField(db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.CharField(max_length=200, blank=True)
    entry_type = models.CharField(
        max_length=17, choices=EntryType.choices, default=EntryType.PURCHASE
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-expense_date", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["apartment", "paid_by", "billing_year"],
                condition=models.Q(entry_type="JOIN_EQUALIZATION"),
                name="one_join_equalization_per_year",
            )
        ]

    def __str__(self) -> str:
        return f"{self.entry_type} {self.amount} by {self.paid_by_id}"
