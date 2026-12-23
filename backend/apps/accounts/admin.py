from django.contrib import admin

from apps.accounts.models import MagicLoginToken, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    """Accounts without passwords: no password fields, login is by Magic Link."""

    list_display = (
        "email",
        "display_name",
        "color_hex",
        "theme_from_color",
        "preferred_language",
        "is_active",
        "is_staff",
    )
    list_filter = (("demo", admin.EmptyFieldListFilter),)
    search_fields = ("email", "display_name")
    exclude = ("password",)
    readonly_fields = ("last_login", "created_at")


@admin.register(MagicLoginToken)
class MagicLoginTokenAdmin(admin.ModelAdmin):
    """Read-only view of issued links (the raw token is never stored)."""

    list_display = ("user", "purpose", "apartment", "created_at", "expires_at", "used_at")
    list_filter = ("purpose",)

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_change_permission(self, request: object, obj: object = None) -> bool:
        return False
