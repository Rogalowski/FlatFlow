from django.contrib import admin

from apps.apartments import payments
from apps.apartments.models import Apartment, Room, Tenancy


class RoomInline(admin.TabularInline):
    model = Room
    extra = 0


@admin.register(Apartment)
class ApartmentAdmin(admin.ModelAdmin):
    """Apartments with their rooms inline. The first day of the week only through the app: it moves
    the whole cleaning calendar. The cover too: the app draws it again (``set_cover``). And the
    payment details: there they need a code from the owner's mailbox. The closed year is a
    record of what was done."""

    list_display = ("name", "owner", "theme_preset", "created_at")
    readonly_fields = (
        "week_starts_on",
        "cover_image",
        "purchases_closed_year",
        *payments.FIELDS,
    )
    inlines = (RoomInline,)


@admin.register(Tenancy)
class TenancyAdmin(admin.ModelAdmin):
    """Stays; no delete in the API, the admin is the escape hatch for a mistaken entry."""

    list_display = ("user", "apartment", "room", "role", "start_date", "end_date", "status")
    list_filter = ("apartment", "status", "access_revoked")
