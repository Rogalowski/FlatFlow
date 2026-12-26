"""Apartments (the tenant-isolation unit), their rooms and the history of stays (tenancies)."""

from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class ApartmentKind(models.TextChoices):
    """Who uses it (D1 of stage 13): it decides about shares, rent and who may edit."""

    FAMILY = "FAMILY"  # one household: costs only, no shares, rent or payments
    SHARED = "SHARED"  # flatmates: costs split, one of them (and his managers) edits
    RENTAL = "RENTAL"  # an owner and tenants: only the owner edits


class ApartmentModule(models.TextChoices):
    """The parts of the app an apartment uses. A part switched off is not shown and sends no
    reminders; its data stays."""

    BILLING = "BILLING"
    EXPENSES = "EXPENSES"
    CLEANING = "CLEANING"
    MAINTENANCE = "MAINTENANCE"
    WASTE = "WASTE"


def all_modules() -> list[str]:
    return list(ApartmentModule.values)


class Apartment(models.Model):
    """One apartment: settings, payment details and theme. Every other resource belongs to one."""

    class RentProration(models.TextChoices):
        BY_MONTH_DAYS = "BY_MONTH_DAYS"
        ANNUAL_DAILY_RATE = "ANNUAL_DAILY_RATE"

    class Theme(models.TextChoices):
        MODERN_TOWER = "MODERN_TOWER"
        FOREST_HOUSE = "FOREST_HOUSE"
        LOFT = "LOFT"

    class ResidentsSee(models.TextChoices):
        """What a resident sees of the others' bills (R1 of stage 8)."""

        NONE = "NONE"  # only his own share
        SHARES = "SHARES"  # the others' utilities (days, weights, breakdown)
        SHARES_AND_RENTS = "SHARES_AND_RENTS"  # also their rent, totals and payment state

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_apartments"
    )
    name = models.CharField(max_length=120)
    kind = models.CharField(
        max_length=6, choices=ApartmentKind.choices, default=ApartmentKind.RENTAL
    )
    modules = models.JSONField(default=all_modules)
    address = models.CharField(max_length=255, blank=True)
    billing_day = models.PositiveSmallIntegerField(
        default=2, validators=[MinValueValidator(1), MaxValueValidator(28)]
    )
    default_payment_due_days = models.PositiveSmallIntegerField(default=7)
    rent_proration_mode = models.CharField(
        max_length=17, choices=RentProration.choices, default=RentProration.BY_MONTH_DAYS
    )
    currency = models.CharField(max_length=3, default="PLN")
    # The first day of a cleaning week, 0 = Monday (``cleaning.services.set_week_start``)
    week_starts_on = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(6)])
    # The last year of shared purchases the timer closed (``expenses.services.remind``): each year
    # once, also when somebody then removes what it carried
    purchases_closed_year = models.PositiveSmallIntegerField(null=True, blank=True)
    theme_preset = models.CharField(
        max_length=12, choices=Theme.choices, default=Theme.MODERN_TOWER
    )
    cover_image = models.ImageField(upload_to="covers/", blank=True)
    bank_account_iban = models.CharField(max_length=34, blank=True)
    bank_recipient_name = models.CharField(max_length=140, blank=True)
    blik_phone = models.CharField(max_length=16, blank=True)
    transfer_title_template = models.CharField(max_length=140, blank=True)
    residents_see = models.CharField(
        max_length=16, choices=ResidentsSee.choices, default=ResidentsSee.NONE
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.name

    @property
    def is_family(self) -> bool:
        return self.kind == ApartmentKind.FAMILY

    def uses(self, module: str) -> bool:
        return module in self.modules

    @property
    def week_shift(self) -> int:
        """How far from Monday its cleaning weeks start: from -3 (Friday) to 3 (Thursday), so most
        of a week lies in the ISO week it is named after."""
        return self.week_starts_on if self.week_starts_on <= 3 else self.week_starts_on - 7

    @property
    def residents_see_rents(self) -> bool:
        return self.residents_see == self.ResidentsSee.SHARES_AND_RENTS


class Room(models.Model):
    """Room of an apartment: area, cost weight (manual or from the area) and its default rent."""

    apartment = models.ForeignKey(Apartment, on_delete=models.CASCADE, related_name="rooms")
    name = models.CharField(max_length=80)
    area_m2 = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    cost_weight = models.DecimalField(max_digits=6, decimal_places=4, default=Decimal("0"))
    auto_weight_from_area = models.BooleanField(default=False)
    base_rent_monthly = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return self.name


class Tenancy(models.Model):
    """A person's stay in a room. Never deleted: the end of a stay archives it.

    ``status`` ARCHIVED is binding; ACTIVE / SCHEDULED follow ``start_date`` (``current_status``).
    ``access_revoked`` (archived stays only) cuts the former tenant off the apartment.
    ``manages``: the parts of the app (``ApartmentModule``) the person edits like the owner, never
    the settings; empty for an ordinary resident (``access.py``).
    """

    class Role(models.TextChoices):
        OWNER_RESIDENT = "OWNER_RESIDENT"
        TENANT = "TENANT"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE"
        SCHEDULED = "SCHEDULED"
        ARCHIVED = "ARCHIVED"

    apartment = models.ForeignKey(Apartment, on_delete=models.PROTECT, related_name="tenancies")
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="tenancies")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tenancies"
    )
    role = models.CharField(max_length=14, choices=Role.choices)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    monthly_rent = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=9, choices=Status.choices)
    manages = models.JSONField(default=list, blank=True)
    access_revoked = models.BooleanField(default=False)
    access_revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start_date", "id"]
        verbose_name_plural = "tenancies"

    def __str__(self) -> str:
        return f"{self.user_id} in {self.room_id} from {self.start_date}"

    def current_status(self, today: date) -> str:
        if self.status == self.Status.ARCHIVED:
            return self.Status.ARCHIVED
        return self.Status.SCHEDULED if self.start_date > today else self.Status.ACTIVE


class OwnershipTransfer(models.Model):
    """The owner offers the apartment to another account; it moves only when that person
    accepts (K5 of stage 7). One waiting offer per apartment."""

    class Status(models.TextChoices):
        PENDING = "PENDING"
        ACCEPTED = "ACCEPTED"
        REJECTED = "REJECTED"
        CANCELLED = "CANCELLED"

    apartment = models.ForeignKey(Apartment, on_delete=models.CASCADE, related_name="transfers")
    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ownership_offers"
    )
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["apartment"],
                condition=models.Q(status="PENDING"),
                name="one_pending_transfer_per_apartment",
            )
        ]

    def __str__(self) -> str:
        return f"{self.apartment_id}: {self.from_user_id} -> {self.to_user_id} {self.status}"
