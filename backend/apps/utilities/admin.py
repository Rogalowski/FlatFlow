from django.contrib import admin

from apps.utilities.models import (
    BillingPeriod,
    Meter,
    MeterReading,
    SharePayment,
    TariffComponent,
    TariffVersion,
    TenancyUtilityExclusion,
    UtilityEntry,
    UtilityParticipantShare,
    UtilityService,
)


@admin.register(UtilityService)
class UtilityServiceAdmin(admin.ModelAdmin):
    """Utilities per apartment."""

    list_display = ("name", "apartment", "code", "is_metered", "allow_opt_out", "is_active")
    list_filter = ("apartment", "code")


@admin.register(TenancyUtilityExclusion)
class TenancyUtilityExclusionAdmin(admin.ModelAdmin):
    list_display = ("tenancy", "utility_service", "valid_from", "valid_to", "reason")


@admin.register(Meter)
class MeterAdmin(admin.ModelAdmin):
    list_display = ("name", "utility_service", "is_active", "installed_at", "replaced_at")


class TariffComponentInline(admin.TabularInline):
    model = TariffComponent
    extra = 0


@admin.register(TariffVersion)
class TariffVersionAdmin(admin.ModelAdmin):
    """Tariffs with their components. The API freezes tariffs of published periods; the admin
    does not, so change prices here only for drafts."""

    list_display = ("name", "utility_service", "valid_from", "valid_to", "split_method")
    inlines = (TariffComponentInline,)


class MeterReadingInline(admin.TabularInline):
    model = MeterReading
    extra = 0


@admin.register(UtilityEntry)
class UtilityEntryAdmin(admin.ModelAdmin):
    list_display = ("billing_period", "utility_service", "calculated_cost_gross")
    inlines = (MeterReadingInline,)


@admin.register(BillingPeriod)
class BillingPeriodAdmin(admin.ModelAdmin):
    """Read the periods here; computing and publishing goes through the API."""

    list_display = ("label", "apartment", "period_type", "status", "due_date")
    list_filter = ("apartment", "status")


class SharePaymentInline(admin.TabularInline):
    """View only: payments go through the API, which recomputes the share."""

    model = SharePayment
    extra = 0

    def has_add_permission(self, request: object, obj: object = None) -> bool:
        return False

    def has_change_permission(self, request: object, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: object, obj: object = None) -> bool:
        return False


@admin.register(UtilityParticipantShare)
class UtilityParticipantShareAdmin(admin.ModelAdmin):
    """View only: shares are computed by the API (recalculate, payments)."""

    list_display = ("billing_period", "tenancy", "grand_total", "amount_paid", "payment_status")
    list_filter = ("payment_status",)
    inlines = (SharePaymentInline,)

    def has_change_permission(self, request: object, obj: object = None) -> bool:
        return False
