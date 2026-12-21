"""Utilities of an apartment: services, opt-outs, meters, tariffs, billing periods and payments."""

from django.conf import settings
from django.db import models

from apps.apartments.models import Apartment, Tenancy


class UtilityService(models.Model):
    """A utility billed in an apartment (gas, electricity, water, trash, Internet, custom)."""

    class Code(models.TextChoices):
        GAS = "GAS"
        ELECTRICITY = "ELECTRICITY"
        WATER = "WATER"
        TRASH = "TRASH"
        INTERNET = "INTERNET"
        CUSTOM = "CUSTOM"

    apartment = models.ForeignKey(
        Apartment, on_delete=models.CASCADE, related_name="utility_services"
    )
    code = models.CharField(max_length=11, choices=Code.choices)
    name = models.CharField(max_length=80)
    unit = models.CharField(max_length=16, blank=True)
    is_metered = models.BooleanField(default=False)
    allow_opt_out = models.BooleanField(default=False)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return self.name


class TenancyUtilityExclusion(models.Model):
    """Opt-out of a stay from a utility for a date range: the person pays 0.00 for it."""

    tenancy = models.ForeignKey(Tenancy, on_delete=models.CASCADE, related_name="exclusions")
    utility_service = models.ForeignKey(
        UtilityService, on_delete=models.CASCADE, related_name="exclusions"
    )
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["valid_from", "id"]

    def __str__(self) -> str:
        return f"{self.tenancy_id} without {self.utility_service_id} from {self.valid_from}"


class Meter(models.Model):
    """A physical meter of a utility; a replaced meter is deactivated and a new one added."""

    utility_service = models.ForeignKey(
        UtilityService, on_delete=models.CASCADE, related_name="meters"
    )
    name = models.CharField(max_length=80)
    serial_number = models.CharField(max_length=64, blank=True)
    is_active = models.BooleanField(default=True)
    installed_at = models.DateField(null=True, blank=True)
    replaced_at = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return self.name


class SplitMethod(models.TextChoices):
    EQUAL = "EQUAL"
    BY_ROOM_WEIGHT = "BY_ROOM_WEIGHT"
    PER_PERSON = "PER_PERSON"


class TariffVersion(models.Model):
    """A dated, cloneable tariff of a utility: net components, VAT, conversion and split method."""

    utility_service = models.ForeignKey(
        UtilityService, on_delete=models.CASCADE, related_name="tariffs"
    )
    name = models.CharField(max_length=80)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    vat_rate = models.DecimalField(max_digits=5, decimal_places=4)
    conversion_factor = models.DecimalField(max_digits=10, decimal_places=5, default=1)
    split_method = models.CharField(max_length=14, choices=SplitMethod.choices)
    is_template = models.BooleanField(default=False)

    class Meta:
        ordering = ["utility_service_id", "valid_from", "id"]

    def __str__(self) -> str:
        return self.name


class TariffComponent(models.Model):
    """One net price of a tariff (fuel, distribution, subscription, ...)."""

    class Kind(models.TextChoices):
        VARIABLE_UNIT = "VARIABLE_UNIT"
        FIXED_MONTHLY_PRORATED = "FIXED_MONTHLY_PRORATED"
        FIXED_MONTHLY_FLAT = "FIXED_MONTHLY_FLAT"
        PER_PERSON = "PER_PERSON"

    tariff_version = models.ForeignKey(
        TariffVersion, on_delete=models.CASCADE, related_name="components"
    )
    name = models.CharField(max_length=80)
    component_type = models.CharField(max_length=22, choices=Kind.choices)
    unit_price_net = models.DecimalField(max_digits=12, decimal_places=6)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return self.name


class BillingPeriod(models.Model):
    """A month or a part of it (move-out): utility entries and the frozen shares of the tenants.

    No unique (apartment, year, month): a month may have sub-periods.
    """

    class Type(models.TextChoices):
        FULL_MONTH = "FULL_MONTH"
        PARTIAL_SUBPERIOD = "PARTIAL_SUBPERIOD"
        MOVE_OUT = "MOVE_OUT"

    class Status(models.TextChoices):
        DRAFT = "DRAFT"
        PUBLISHED = "PUBLISHED"
        CLOSED = "CLOSED"

    apartment = models.ForeignKey(
        Apartment, on_delete=models.PROTECT, related_name="billing_periods"
    )
    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    period_type = models.CharField(max_length=17, choices=Type.choices, default=Type.FULL_MONTH)
    date_from = models.DateField()
    date_to = models.DateField()
    days_in_month = models.PositiveSmallIntegerField()
    reading_date = models.DateField(null=True, blank=True)
    include_rent = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    label = models.CharField(max_length=60)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.DRAFT)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["date_from", "id"]

    def __str__(self) -> str:
        return self.label


class UtilityEntry(models.Model):
    """One utility billed in a period, with its pinned tariff and the computed cost."""

    billing_period = models.ForeignKey(
        BillingPeriod, on_delete=models.CASCADE, related_name="entries"
    )
    utility_service = models.ForeignKey(
        UtilityService, on_delete=models.PROTECT, related_name="entries"
    )
    tariff_version = models.ForeignKey(
        TariffVersion, on_delete=models.PROTECT, related_name="entries"
    )
    date_from = models.DateField()
    date_to = models.DateField()
    days_count = models.PositiveSmallIntegerField()
    reading_date = models.DateField(null=True, blank=True)
    manual_quantity = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    calculated_usage = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    calculated_cost_gross = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    override_cost_gross = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    split_method_override = models.CharField(max_length=14, choices=SplitMethod.choices, blank=True)

    class Meta:
        ordering = ["utility_service__sort_order", "utility_service_id"]
        verbose_name_plural = "utility entries"
        constraints = [
            models.UniqueConstraint(
                fields=["billing_period", "utility_service"], name="one_entry_per_utility"
            )
        ]

    def __str__(self) -> str:
        return f"{self.utility_service_id} in {self.billing_period_id}"


class MeterReading(models.Model):
    """Meter state before and after a period; ``value_before`` is always editable."""

    utility_entry = models.ForeignKey(
        UtilityEntry, on_delete=models.CASCADE, related_name="readings"
    )
    meter = models.ForeignKey(Meter, on_delete=models.PROTECT, related_name="readings")
    value_before = models.DecimalField(max_digits=12, decimal_places=3)
    value_after = models.DecimalField(max_digits=12, decimal_places=3)

    class Meta:
        ordering = ["meter_id"]

    def __str__(self) -> str:
        return f"{self.meter_id}: {self.value_before} -> {self.value_after}"


class UtilityParticipantShare(models.Model):
    """The frozen bill of one stay in a period: utilities, optional rent and the payment state."""

    class PaymentStatus(models.TextChoices):
        UNPAID = "UNPAID"
        PARTIAL = "PARTIAL"
        PAID = "PAID"

    billing_period = models.ForeignKey(
        BillingPeriod, on_delete=models.CASCADE, related_name="shares"
    )
    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="shares")
    days_present = models.PositiveSmallIntegerField()
    room_weight_snapshot = models.DecimalField(max_digits=6, decimal_places=4)
    effective_weight_snapshot = models.DecimalField(max_digits=6, decimal_places=4)
    excluded_services_json = models.JSONField(default=list)
    media_breakdown_json = models.JSONField(default=dict)
    media_total = models.DecimalField(max_digits=10, decimal_places=2)
    rent_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    manual_adjustment = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=10, decimal_places=2)
    due_date = models.DateField(null=True, blank=True)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    remaining_amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_status = models.CharField(
        max_length=7, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID
    )
    transfer_title = models.CharField(max_length=140, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["billing_period_id", "tenancy__room__sort_order", "tenancy_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["billing_period", "tenancy"], name="one_share_per_tenancy"
            )
        ]

    def __str__(self) -> str:
        return f"{self.tenancy_id} in {self.billing_period_id}: {self.grand_total}"


class SharePayment(models.Model):
    """A full or partial payment of a share; adding or deleting one recomputes the share."""

    class Method(models.TextChoices):
        TRANSFER = "TRANSFER"
        BLIK = "BLIK"
        CASH = "CASH"
        OTHER = "OTHER"

    share = models.ForeignKey(
        UtilityParticipantShare, on_delete=models.CASCADE, related_name="payments"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    paid_at = models.DateField()
    payment_method = models.CharField(max_length=8, choices=Method.choices)
    note = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["paid_at", "id"]

    def __str__(self) -> str:
        return f"{self.amount} for {self.share_id}"
