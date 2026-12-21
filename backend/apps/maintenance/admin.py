from django.contrib import admin

from apps.maintenance.models import MaintenanceItem


@admin.register(MaintenanceItem)
class MaintenanceItemAdmin(admin.ModelAdmin):
    list_display = ("name", "apartment", "last_done_date", "interval_days", "notify_email_enabled")
    list_filter = ("apartment",)
