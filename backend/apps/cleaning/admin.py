from django.contrib import admin

from apps.cleaning.models import (
    CleaningDutyType,
    CleaningScheduleSlot,
    CleaningSwapRequest,
    CleaningTaskAssignment,
)


@admin.register(CleaningDutyType)
class CleaningDutyTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "apartment", "is_default", "is_active")


class AssignmentInline(admin.TabularInline):
    model = CleaningTaskAssignment
    extra = 0
    fields = ("duty_type", "assigned_date", "assigned_users", "status")


@admin.register(CleaningScheduleSlot)
class CleaningScheduleSlotAdmin(admin.ModelAdmin):
    """Weeks with their assignments."""

    list_display = ("__str__", "apartment", "week_start", "is_skipped")
    list_filter = ("apartment", "iso_year", "is_skipped")
    inlines = (AssignmentInline,)


@admin.register(CleaningSwapRequest)
class CleaningSwapRequestAdmin(admin.ModelAdmin):
    list_display = ("requester", "target_user", "status", "created_at")
    list_filter = ("status",)
