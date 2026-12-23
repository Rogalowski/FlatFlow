from django.contrib import admin

from apps.waste.models import WastePickup


@admin.register(WastePickup)
class WastePickupAdmin(admin.ModelAdmin):
    list_display = ("date", "fraction", "label", "apartment", "last_notified_at")
    list_filter = ("fraction", "apartment")
