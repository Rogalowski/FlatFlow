"""The waste calendar: adding many days at once, moving one, clearing a kind, and the reminder
on the evening before."""

from collections.abc import Iterable
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any

from django.db import transaction
from django.db.models import Max, Window
from django.utils import timezone

from apps.apartments.models import Apartment, ApartmentModule
from apps.apartments.services import residents
from apps.core.errors import ApiError
from apps.notifications.models import Notification
from apps.notifications.services import Reminders, notify
from apps.waste.models import WasteFraction, WastePickup
from apps.waste.schemas import PickupIn

EVENING_HOUR = 18  # the reminder of tomorrow's collection goes out from 18:00 local time
AHEAD = timedelta(days=2 * 366)
MAX_UPCOMING = 1000  # per apartment: about three years of every kind
ENDS_SOON = timedelta(days=21)
TILE_DAYS = 3

NAMES: dict[str, dict[str, str]] = {
    "pl": {
        WasteFraction.MIXED: "zmieszane",
        WasteFraction.PLASTIC: "plastik i metal",
        WasteFraction.PAPER: "papier",
        WasteFraction.GLASS: "szkło",
        WasteFraction.BIO: "bio",
        WasteFraction.ASH: "popiół",
        WasteFraction.BULKY: "gabaryty",
    },
    "en": {
        WasteFraction.MIXED: "mixed waste",
        WasteFraction.PLASTIC: "plastic and metal",
        WasteFraction.PAPER: "paper",
        WasteFraction.GLASS: "glass",
        WasteFraction.BIO: "bio",
        WasteFraction.ASH: "ash",
        WasteFraction.BULKY: "bulky waste",
    },
}


def _lock(apartment: Apartment) -> None:
    """Two people adding the same days: the second one waits and skips them."""
    Apartment.objects.select_for_update().filter(pk=apartment.pk).first()


def _check_day(day: date, today: date) -> None:
    if not today <= day <= today + AHEAD:
        raise ApiError(400, "invalid_dates", "A collection is from today up to two years ahead")


def get_pickup(apartment: Apartment, pickup_id: int) -> WastePickup:
    pickup = apartment.waste_pickups.filter(pk=pickup_id).first()
    if pickup is None:
        raise ApiError(404, "not_found", "Not found")
    return pickup


def add_pickups(apartment: Apartment, wanted: Iterable[PickupIn], today: date) -> dict[str, int]:
    """Add the days that are not in the calendar yet; returns how many were added and skipped."""
    asked = [(p.date, p.fraction.value, p.label) for p in wanted]
    for day, _, _ in asked:
        _check_day(day, today)
    with transaction.atomic():
        _lock(apartment)
        upcoming = set(
            apartment.waste_pickups.filter(date__gte=today).values_list("date", "fraction", "label")
        )
        new = [key for key in dict.fromkeys(asked) if key not in upcoming]
        if len(upcoming) + len(new) > MAX_UPCOMING:
            raise ApiError(409, "too_many_pickups", f"At most {MAX_UPCOMING} upcoming collections")
        WastePickup.objects.bulk_create(
            WastePickup(apartment=apartment, date=day, fraction=fraction, label=label)
            for day, fraction, label in new
        )
    return {"added": len(new), "skipped": len(asked) - len(new)}


def move_pickup(pickup: WastePickup, day: date, today: date) -> WastePickup:
    """Another day (a public holiday); the reminder goes out again, for the new day."""
    _check_day(day, today)
    with transaction.atomic():
        _lock(pickup.apartment)
        pickup = get_pickup(pickup.apartment, pickup.pk)  # removed while waiting: 404
        taken = pickup.apartment.waste_pickups.filter(
            date=day, fraction=pickup.fraction, label=pickup.label
        ).exclude(pk=pickup.pk)
        if taken.exists():
            raise ApiError(409, "pickup_exists", "This waste is already collected on that day")
        if day != pickup.date:
            pickup.date = day
            pickup.last_notified_at = None
            pickup.save(update_fields=["date", "last_notified_at"])
    return pickup


def clear_upcoming(apartment: Apartment, fraction: str, label: str, today: date) -> int:
    """Remove every collection of one kind from today on (a new timetable replaces the old)."""
    removed, _ = apartment.waste_pickups.filter(
        fraction=fraction, label=label, date__gte=today
    ).delete()
    return removed


def upcoming(apartment: Apartment, today: date) -> dict[str, Any]:
    """The dashboard tile: the next days with everything collected on each, and whether the
    calendar runs out (``last_date`` ``None``: it is empty)."""
    # Every kind may be collected on one day: enough rows for the days of the tile. The last day
    # is counted over the whole calendar, before the limit
    rows = apartment.waste_pickups.filter(date__gte=today).annotate(last=Window(Max("date")))
    days: dict[date, list[WastePickup]] = {}
    last: date | None = None
    for pickup in rows[: TILE_DAYS * len(WasteFraction)]:
        last = pickup.last
        days.setdefault(pickup.date, []).append(pickup)
    return {
        "days": [{"date": day, "pickups": found} for day, found in days.items()][:TILE_DAYS],
        "last_date": last,
        "ends_soon": last is None or last <= today + ENDS_SOON,
    }


def remind(now: datetime, run: Reminders) -> None:
    """From 18:00, what is collected tomorrow: one notification for each resident with an
    account, each collection once."""
    local = timezone.localtime(now)
    if local.hour < EVENING_HOUR:
        return
    tomorrow = local.date() + timedelta(days=1)
    due: dict[int, list[WastePickup]] = {}
    for pickup in WastePickup.objects.filter(
        date=tomorrow, last_notified_at__isnull=True, apartment__owner__demo=None
    ).select_related("apartment"):
        due.setdefault(pickup.apartment_id, []).append(pickup)
    for pickups in due.values():
        apartment = pickups[0].apartment
        if apartment.uses(ApartmentModule.WASTE):
            run.attempt(f"waste {apartment.pk}", partial(_tell, apartment, pickups, now))


def _tell(apartment: Apartment, pickups: list[WastePickup], now: datetime) -> int:
    day = pickups[0].date
    # Recorded first: a run killed halfway does not tell the same people again
    WastePickup.objects.filter(pk__in=[p.pk for p in pickups]).update(last_notified_at=now)
    people = {
        stay.user_id: stay.user
        for stay in residents(apartment, day)
        if stay.user.has_account and not stay.access_revoked
    }

    def context(language: str) -> dict[str, Any]:
        names = NAMES.get(language, NAMES["pl"])
        return {"day": day, "waste": ", ".join(p.label or names[p.fraction] for p in pickups)}

    for person in people.values():
        notify(
            person,
            Notification.Event.WASTE_PICKUP,
            context,
            apartment=apartment,
            action_url=f"/apartments/{apartment.pk}/waste",
            email=True,
            now=now,
        )
    return len(people)
