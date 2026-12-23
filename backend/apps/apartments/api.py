"""Apartments, cover image, rooms and tenancies (``/api/apartments/``)."""

from typing import Any

from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from ninja import File, Router, Status, UploadedFile

from apps.accounts.services import client_ip, current_user
from apps.apartments import services
from apps.apartments.access import get_membership, member_apartments, require_owner
from apps.apartments.models import Apartment, OwnershipTransfer, Room, Tenancy
from apps.apartments.schemas import (
    ApartmentIn,
    ApartmentOut,
    ApartmentPatch,
    ArchiveIn,
    RemoveIn,
    ReplaceIn,
    ReplaceOut,
    RespondIn,
    RevokeIn,
    RoomIn,
    RoomOut,
    RoomPatch,
    TenancyCreateIn,
    TenancyOut,
    TenancyPatch,
    TransferIn,
    TransferOut,
)
from apps.core.errors import ApiError

router = Router(tags=["apartments"])


# --- Apartments --------------------------------------------------------------------------------


@router.get("/", response=list[ApartmentOut])
def list_apartments(request: HttpRequest) -> QuerySet[Apartment]:
    return member_apartments(current_user(request))


@router.post("/", response={201: ApartmentOut})
def create_apartment(request: HttpRequest, payload: ApartmentIn) -> Status[Apartment]:
    """The creator becomes the owner (D12: in private mode only staff and existing owners)."""
    return Status(
        201, services.create_apartment(current_user(request), payload, timezone.localdate())
    )


@router.get("/{apartment_id}/", response=ApartmentOut)
def get_apartment(request: HttpRequest, apartment_id: int) -> Apartment:
    return get_membership(current_user(request), apartment_id).apartment


@router.patch("/{apartment_id}/", response=ApartmentOut)
def update_apartment(request: HttpRequest, apartment_id: int, payload: ApartmentPatch) -> Apartment:
    apartment = require_owner(current_user(request), apartment_id)
    return services.update_apartment(apartment, payload.changes())


@router.delete("/{apartment_id}/", response={204: None})
def delete_apartment(request: HttpRequest, apartment_id: int) -> Status[None]:
    services.delete_apartment(require_owner(current_user(request), apartment_id))
    return Status(204, None)


@router.post("/{apartment_id}/cover/", response=ApartmentOut)
def upload_cover(request: HttpRequest, apartment_id: int, file: File[UploadedFile]) -> Apartment:
    """Own cover image (JPEG / PNG / WebP, up to 5 MB) instead of the theme's SVG."""
    apartment = require_owner(current_user(request), apartment_id)
    services.set_cover(apartment, file)
    return apartment


@router.delete("/{apartment_id}/cover/", response=ApartmentOut)
def delete_cover(request: HttpRequest, apartment_id: int) -> Apartment:
    apartment = require_owner(current_user(request), apartment_id)
    apartment.cover_image.delete(save=True)
    return apartment


# --- Rooms -------------------------------------------------------------------------------------


def _room(apartment: Apartment, room_id: int) -> Room:
    room = apartment.rooms.filter(pk=room_id).first()
    if room is None:
        raise ApiError(404, "not_found", "Room not found")
    return room


@router.get("/{apartment_id}/rooms/", response=list[RoomOut])
def list_rooms(request: HttpRequest, apartment_id: int) -> QuerySet[Room]:
    user = current_user(request)
    return services.visible_rooms(get_membership(user, apartment_id), user)


@router.post("/{apartment_id}/rooms/", response={201: RoomOut})
def create_room(request: HttpRequest, apartment_id: int, payload: RoomIn) -> Status[Room]:
    apartment = require_owner(current_user(request), apartment_id)
    room = Room(apartment=apartment, **payload.model_dump())
    return Status(201, services.save_room(room, timezone.localdate()))


@router.patch("/{apartment_id}/rooms/{room_id}/", response=RoomOut)
def update_room(request: HttpRequest, apartment_id: int, room_id: int, payload: RoomPatch) -> Room:
    apartment = require_owner(current_user(request), apartment_id)
    return services.save_room(_room(apartment, room_id), timezone.localdate(), payload.changes())


@router.delete("/{apartment_id}/rooms/{room_id}/", response={204: None})
def delete_room(request: HttpRequest, apartment_id: int, room_id: int) -> Status[None]:
    apartment = require_owner(current_user(request), apartment_id)
    services.delete_room(_room(apartment, room_id))
    return Status(204, None)


# --- Tenancies ---------------------------------------------------------------------------------


@router.get("/{apartment_id}/tenancies/", response=list[TenancyOut])
def list_tenancies(request: HttpRequest, apartment_id: int) -> QuerySet[Tenancy]:
    user = current_user(request)
    membership = get_membership(user, apartment_id)
    return services.visible_tenancies(membership, user, timezone.localdate())


@router.post("/{apartment_id}/tenancies/", response={201: TenancyOut})
def create_tenancy(
    request: HttpRequest, apartment_id: int, payload: TenancyCreateIn
) -> Status[Tenancy]:
    """New stay; mails an invitation (``send_invite``) unless the person is the owner or has no
    e-mail address (only in a family)."""
    apartment = require_owner(current_user(request), apartment_id)
    return Status(201, services.add_tenancy(apartment, payload, timezone.localdate()))


@router.patch("/{apartment_id}/tenancies/{tenancy_id}/", response=TenancyOut)
def update_tenancy(
    request: HttpRequest, apartment_id: int, tenancy_id: int, payload: TenancyPatch
) -> Tenancy:
    apartment = require_owner(current_user(request), apartment_id)
    tenancy = services.get_tenancy(apartment, tenancy_id)
    return services.update_tenancy(
        tenancy, payload.changes(), timezone.localdate(), client_ip(request)
    )


@router.post("/{apartment_id}/tenancies/{tenancy_id}/archive/", response=TenancyOut)
def archive_tenancy(
    request: HttpRequest, apartment_id: int, tenancy_id: int, payload: ArchiveIn
) -> Tenancy:
    apartment = require_owner(current_user(request), apartment_id)
    tenancy = services.get_tenancy(apartment, tenancy_id)
    return services.archive_tenancy(tenancy, payload.end_date, timezone.localdate())


@router.post("/{apartment_id}/tenancies/{tenancy_id}/replace/", response={201: ReplaceOut})
def replace_tenancy(
    request: HttpRequest, apartment_id: int, tenancy_id: int, payload: ReplaceIn
) -> Status[dict[str, Any]]:
    apartment = require_owner(current_user(request), apartment_id)
    tenancy = services.get_tenancy(apartment, tenancy_id)
    archived, created = services.replace_tenancy(tenancy, payload, timezone.localdate())
    return Status(201, {"archived": archived, "created": created})


@router.post("/{apartment_id}/tenancies/{tenancy_id}/invite/", response={204: None})
def invite(request: HttpRequest, apartment_id: int, tenancy_id: int) -> Status[None]:
    apartment = require_owner(current_user(request), apartment_id)
    services.invite(services.get_tenancy(apartment, tenancy_id))
    return Status(204, None)


@router.post("/{apartment_id}/tenancies/{tenancy_id}/revoke-access/", response=TenancyOut)
def revoke_access(
    request: HttpRequest, apartment_id: int, tenancy_id: int, payload: RevokeIn
) -> Tenancy:
    """'Cut off access after settlement' switch of an archived stay."""
    apartment = require_owner(current_user(request), apartment_id)
    tenancy = services.get_tenancy(apartment, tenancy_id)
    return services.set_access_revoked(tenancy, payload.revoked)


@router.post("/{apartment_id}/tenancies/{tenancy_id}/remove/", response=TenancyOut)
def remove_person(
    request: HttpRequest, apartment_id: int, tenancy_id: int, payload: RemoveIn
) -> Tenancy:
    """Remove the person from the apartment: the stay ends and the access is cut off."""
    apartment = require_owner(current_user(request), apartment_id)
    tenancy = services.get_tenancy(apartment, tenancy_id)
    return services.remove_person(tenancy, payload, timezone.localdate())


# --- Ownership transfer (K5 of stage 7) ------------------------------------------------------


@router.post("/{apartment_id}/transfer/", response={201: TransferOut})
def offer_transfer(
    request: HttpRequest, apartment_id: int, payload: TransferIn
) -> Status[OwnershipTransfer]:
    """The owner offers the apartment to another account; it moves when that person accepts."""
    owner = current_user(request)
    apartment = require_owner(owner, apartment_id)
    return Status(201, services.offer_transfer(apartment, owner, payload, client_ip(request)))


transfers_router = Router(tags=["apartments"])


@transfers_router.get("/", response=list[TransferOut])
def list_transfers(request: HttpRequest) -> QuerySet[OwnershipTransfer]:
    """Waiting offers the user made or got (each side sees only its own)."""
    return services.transfers_of(current_user(request))


@transfers_router.post("/{transfer_id}/respond/", response=TransferOut)
def respond_transfer(
    request: HttpRequest, transfer_id: int, payload: RespondIn
) -> OwnershipTransfer:
    """Only the recipient decides."""
    return services.respond_transfer(
        current_user(request), transfer_id, payload.accept, timezone.localdate()
    )


@transfers_router.post("/{transfer_id}/cancel/", response=TransferOut)
def cancel_transfer(request: HttpRequest, transfer_id: int) -> OwnershipTransfer:
    """Only the owner who offered withdraws."""
    return services.cancel_transfer(current_user(request), transfer_id)
