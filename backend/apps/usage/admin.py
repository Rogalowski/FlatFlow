from django.contrib import admin
from django.http import HttpRequest

from apps.usage.models import UsageEvent


@admin.register(UsageEvent)
class UsageEventAdmin(admin.ModelAdmin):
    """Read only: the browser records the events, ``prune_usage`` removes the old ones."""

    list_display = ("created_at", "kind", "name", "route", "user")
    list_filter = ("kind",)
    list_select_related = ("user",)
    search_fields = ("name",)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False
