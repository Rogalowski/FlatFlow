"""The waste calendar (``/api/apartments/{id}/waste/``): every member reads it, the owner and
the managers change it."""

from datetime import date

from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from ninja import Router, Status

from apps.accounts.services import current_user
from apps.apartments.access import get_membership, require_manager
from apps.apartments.models import ApartmentModule
from apps.waste import services
from apps.waste.models import WasteFraction, WastePickup
from apps.waste.schemas import (
    PickupOut,
    PickupPatch,
    PickupsAddedOut,
    PickupsIn,
    PickupsRemovedOut,
)

router = Router(tags=["waste"])
PART = ApartmentModule.WASTE  # what a manager needs to change anything here
BASE = "/apartments/{apartment_id}/waste"


@router.get(BASE + "/", response=list[PickupOut])
def list_pickups(
    request: HttpRequest,
    apartment_id: int,
    date_from: date | None = None,
    date_to: date | None = None,
) -> QuerySet[WastePickup]:
    """The collections of the range, soonest first; by default from today on."""
    apartment = get_membership(current_user(request), apartment_id).apartment
    pickups = apartment.waste_pickups.filter(date__gte=date_from or timezone.localdate())
    return pickups.filter(date__lte=date_to) if date_to else pickups


@router.post(BASE + "/", response={201: PickupsAddedOut})
def add_pickups(
    request: HttpRequest, apartment_id: int, payload: PickupsIn
) -> Status[dict[str, int]]:
    apartment = require_manager(current_user(request), apartment_id, PART)
    return Status(201, services.add_pickups(apartment, payload.pickups, timezone.localdate()))


@router.delete(BASE + "/", response=PickupsRemovedOut)
def clear_upcoming(
    request: HttpRequest, apartment_id: int, fraction: WasteFraction, label: str = ""
) -> dict[str, int]:
    """Every upcoming collection of one kind; the past ones stay."""
    apartment = require_manager(current_user(request), apartment_id, PART)
    today = timezone.localdate()
    return {"removed": services.clear_upcoming(apartment, fraction, label, today)}


@router.patch(BASE + "/{pickup_id}/", response=PickupOut)
def move_pickup(
    request: HttpRequest, apartment_id: int, pickup_id: int, payload: PickupPatch
) -> WastePickup:
    apartment = require_manager(current_user(request), apartment_id, PART)
    pickup = services.get_pickup(apartment, pickup_id)
    return services.move_pickup(pickup, payload.date, timezone.localdate())


@router.delete(BASE + "/{pickup_id}/", response={204: None})
def delete_pickup(request: HttpRequest, apartment_id: int, pickup_id: int) -> Status[None]:
    apartment = require_manager(current_user(request), apartment_id, PART)
    services.get_pickup(apartment, pickup_id).delete()
    return Status(204, None)
