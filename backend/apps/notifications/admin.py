from django.contrib import admin

from apps.notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """Sent notifications, read only (they are created by the application)."""

    list_display = ("recipient", "event_type", "title", "is_read", "email_sent", "created_at")
    list_filter = ("event_type", "is_read", "email_sent")

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_change_permission(self, request: object, obj: object = None) -> bool:
        return False
