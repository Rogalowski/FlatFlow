"""Business rules of apartments, rooms and stays: weights, overlaps, handover and revoked access."""

import logging
from datetime import date, timedelta
from decimal import Decimal
from smtplib import SMTPException
from typing import Any
from uuid import uuid4

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.colors import ensure_apartment_user_color
from apps.accounts.models import MagicLoginToken, User
from apps.accounts.services import end_sessions, get_or_create_user, send_link
from apps.apartments.access import Membership, is_locked_out
from apps.apartments.models import Apartment, Room, Tenancy
from apps.apartments.schemas import ApartmentIn, ReplaceIn, TenancyCreateIn
from apps.core.allocation import allocate
from apps.core.errors import ApiError

logger = logging.getLogger(__name__)

WEIGHT_QUANTUM = Decimal("0.0001")
COVER_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


# --- Apartments --------------------------------------------------------------------------------


def create_apartment(user: User, data: ApartmentIn) -> Apartment:
    """In private mode only staff and existing owners create apartments, not invited tenants."""
    if not (user.is_staff or settings.ALLOW_PUBLIC_SIGNUP or user.owned_apartments.exists()):
        raise ApiError(403, "apartment_creation_not_allowed", "Only owners can create apartments")
    return Apartment.objects.create(owner=user, **data.model_dump())


def _lock(apartment_id: int) -> None:
    """Serialize the checks-then-writes of one apartment (weights, overlapping stays)."""
    Apartment.objects.select_for_update().filter(pk=apartment_id).first()


def delete_apartment(apartment: Apartment) -> None:
    """Only an apartment without stays and billing periods can go (history is never deleted)."""
    if apartment.tenancies.exists() or apartment.billing_periods.exists():
        raise ApiError(409, "apartment_has_tenancies", "The apartment has tenancies or bills")
    apartment.cover_image.delete(save=False)
    apartment.delete()


def set_cover(apartment: Apartment, upload: UploadedFile[bytes]) -> None:
    """Replace the cover image with a verified JPEG / PNG / WebP under a random file name."""
    if upload.size is None or upload.size > settings.COVER_IMAGE_MAX_BYTES:
        raise ApiError(400, "image_too_large", "The image is larger than 5 MB")
    try:
        image = forms.ImageField().clean(upload)
    except ValidationError as exc:
        raise ApiError(400, "invalid_image", "The file is not an image") from exc
    extension = COVER_FORMATS.get(image.image.format)
    if extension is None:
        raise ApiError(400, "invalid_image", "Only JPEG, PNG and WebP images are accepted")
    upload.seek(0)
    apartment.cover_image.delete(save=False)
    apartment.cover_image.save(f"{uuid4().hex}.{extension}", upload, save=True)


# --- Rooms -------------------------------------------------------------------------------------


def save_room(room: Room, today: date, changes: dict[str, Any] | None = None) -> Room:
    """Apply ``changes``, save and recompute the area-based weights of the apartment.

    A room with a current or future stay cannot be deactivated: its weight must keep counting.
    """
    for field, value in (changes or {}).items():
        setattr(room, field, value)
    if room.auto_weight_from_area and not room.area_m2:
        raise ApiError(400, "area_required", "An area-based weight needs area_m2")
    with transaction.atomic():
        _lock(room.apartment_id)
        if not room.is_active and room.pk and _not_ended(room.tenancies.all(), today).exists():
            raise ApiError(409, "room_in_use", "The room has a current or future tenancy")
        room.save()
        recompute_weights(room.apartment)
    room.refresh_from_db()
    return room


def recompute_weights(apartment: Apartment) -> None:
    """Area-based rooms share what the manual weights of the active rooms leave of 1.0000.

    Raises 400 when the manual weights alone exceed 1.0000.
    """
    rooms = list(apartment.rooms.select_for_update().filter(is_active=True))
    manual = sum((r.cost_weight for r in rooms if not r.auto_weight_from_area), Decimal(0))
    if manual > 1:
        raise ApiError(400, "room_weights_exceed_one", "Room weights add up to more than 1.0000")
    auto = [r for r in rooms if r.auto_weight_from_area]
    if not auto:
        return
    rest = Decimal(1) - manual
    areas = [r.area_m2 or Decimal(0) for r in auto]
    weights = allocate(rest, areas, WEIGHT_QUANTUM) if rest else [Decimal(0)] * len(auto)
    for room, weight in zip(auto, weights, strict=True):
        room.cost_weight = weight
    Room.objects.bulk_update(auto, ["cost_weight"])


def delete_room(room: Room) -> None:
    with transaction.atomic():
        _lock(room.apartment_id)
        if room.tenancies.exists():
            raise ApiError(409, "room_in_use", "The room has tenancies; deactivate it instead")
        room.delete()
        recompute_weights(room.apartment)


def visible_rooms(membership: Membership, user: User) -> QuerySet[Room]:
    """All rooms for the owner, the participant's own rooms otherwise."""
    rooms = membership.apartment.rooms.all()
    return rooms if membership.is_owner else rooms.filter(tenancies__user=user).distinct()


# --- Tenancies ---------------------------------------------------------------------------------


def residents(apartment: Apartment, on: date) -> list[Tenancy]:
    """Stays covering the day ``on`` (by dates, archived or not), oldest first: the people who
    share purchases and cleaning that day."""
    return list(
        apartment.tenancies.filter(start_date__lte=on)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=on))
        .select_related("user", "room")
        .order_by("start_date", "id")
    )


def _not_ended(tenancies: QuerySet[Tenancy], today: date) -> QuerySet[Tenancy]:
    """Stays that are not archived and have not ended: current or future."""
    return tenancies.exclude(status=Tenancy.Status.ARCHIVED).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    )


def visible_tenancies(membership: Membership, user: User, today: date) -> QuerySet[Tenancy]:
    """All stays for the owner. A participant living here sees their own stays and the active
    co-tenants; a former tenant only their own history."""
    tenancies = membership.apartment.tenancies.select_related("room", "user", "apartment")
    if membership.is_owner:
        return tenancies
    own = Q(user=user)
    if not _not_ended(tenancies.filter(own), today).exists():
        return tenancies.filter(own)
    active = _not_ended(tenancies, today).filter(start_date__lte=today)
    return tenancies.filter(own | Q(pk__in=active.values("pk")))


def get_tenancy(apartment: Apartment, tenancy_id: int) -> Tenancy:
    tenancy = (
        apartment.tenancies.select_related("room", "user", "apartment")
        .filter(pk=tenancy_id)
        .first()
    )
    if tenancy is None:
        raise ApiError(404, "not_found", "Not found")
    return tenancy


def save_tenancy(tenancy: Tenancy, today: date) -> Tenancy:
    """Validate dates and overlaps, set the status from the dates (ARCHIVED stays) and save.

    A room may have several stays at a time (a couple); a person has one stay per apartment
    at a time.
    """
    if tenancy.end_date is not None and tenancy.end_date < tenancy.start_date:
        raise ApiError(400, "invalid_dates", "end_date is before start_date")
    if tenancy.status == Tenancy.Status.ARCHIVED and tenancy.end_date is None:
        raise ApiError(400, "invalid_dates", "An archived tenancy needs an end_date")
    with transaction.atomic():
        _lock(tenancy.apartment_id)
        overlapping = Tenancy.objects.exclude(pk=tenancy.pk).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=tenancy.start_date),
            apartment_id=tenancy.apartment_id,
            user_id=tenancy.user_id,
        )
        if tenancy.end_date is not None:
            overlapping = overlapping.filter(start_date__lte=tenancy.end_date)
        if overlapping.exists():
            raise ApiError(409, "user_already_resident", "The person already lives here then")
        if tenancy.status != Tenancy.Status.ARCHIVED:
            tenancy.status = tenancy.current_status(today)
        tenancy.save()
        ensure_apartment_user_color(tenancy.user, tenancy.apartment)
    return tenancy


def _new_tenancy(
    room: Room, user: User, start: date, end: date | None, rent: Decimal | None, today: date
) -> Tenancy:
    if not room.is_active:
        raise ApiError(400, "room_inactive", "The room is not active")
    role = (
        Tenancy.Role.OWNER_RESIDENT if user.pk == room.apartment.owner_id else Tenancy.Role.TENANT
    )
    tenancy = Tenancy(
        apartment=room.apartment,
        room=room,
        user=user,
        role=role,
        start_date=start,
        end_date=end,
        monthly_rent=rent,
        status=Tenancy.Status.ACTIVE,
    )
    return save_tenancy(tenancy, today)


def add_tenancy(apartment: Apartment, data: TenancyCreateIn, today: date) -> Tenancy:
    """New stay of a person (an existing account or a new one) in a room, with an invitation."""
    room = apartment.rooms.filter(pk=data.room_id).first()
    if room is None:
        raise ApiError(404, "not_found", "Room not found")
    rent = data.monthly_rent if "monthly_rent" in data.model_fields_set else room.base_rent_monthly
    with transaction.atomic():
        user = get_or_create_user(data.email, data.display_name, data.preferred_language)
        tenancy = _new_tenancy(room, user, data.start_date, data.end_date, rent, today)
    if data.send_invite and tenancy.role == Tenancy.Role.TENANT:
        _invite_after_commit(user, apartment)
    return tenancy


def update_tenancy(tenancy: Tenancy, changes: dict[str, Any], today: date) -> Tenancy:
    for field, value in changes.items():
        setattr(tenancy, field, value)
    return save_tenancy(tenancy, today)


def archive_tenancy(tenancy: Tenancy, end_date: date, today: date) -> Tenancy:
    if tenancy.status == Tenancy.Status.ARCHIVED:
        raise ApiError(409, "tenancy_archived", "The tenancy is already archived")
    tenancy.end_date = end_date
    tenancy.status = Tenancy.Status.ARCHIVED
    return save_tenancy(tenancy, today)


def replace_tenancy(tenancy: Tenancy, data: ReplaceIn, today: date) -> tuple[Tenancy, Tenancy]:
    """Handover: archive the stay and move the new person into the same room."""
    room = tenancy.room
    start = data.start_date or data.end_date + timedelta(days=1)
    rent = data.monthly_rent if "monthly_rent" in data.model_fields_set else room.base_rent_monthly
    with transaction.atomic():
        archive_tenancy(tenancy, data.end_date, today)
        user = get_or_create_user(data.email, data.display_name, data.preferred_language)
        new = _new_tenancy(room, user, start, None, rent, today)
    if data.send_invite and new.role == Tenancy.Role.TENANT:
        _invite_after_commit(user, room.apartment)
    return tenancy, new


def _invite_after_commit(user: User, apartment: Apartment) -> None:
    """The stay is saved already: a mail failure must not turn it into an error (and a retry
    into 409). The owner sends the invitation again with ``invite/``."""
    try:
        send_link(user, MagicLoginToken.Purpose.INVITE, apartment)
    except SMTPException, OSError:
        logger.exception("Invitation mail to user %s failed", user.pk)


def invite(tenancy: Tenancy) -> None:
    """Mail the invitation link again (at most MAGIC_LINK_RATE_PER_EMAIL per window)."""
    if tenancy.status == Tenancy.Status.ARCHIVED:
        raise ApiError(409, "tenancy_archived", "The tenancy is archived")
    if tenancy.role == Tenancy.Role.OWNER_RESIDENT:
        raise ApiError(400, "owner_tenancy", "The owner needs no invitation")
    since = timezone.now() - timedelta(minutes=settings.MAGIC_LINK_RATE_WINDOW_MINUTES)
    recent = tenancy.user.magic_tokens.filter(
        purpose=MagicLoginToken.Purpose.INVITE, created_at__gte=since
    )
    if recent.count() >= settings.MAGIC_LINK_RATE_PER_EMAIL:
        raise ApiError(429, "rate_limited", "Too many invitations, try again later")
    send_link(tenancy.user, MagicLoginToken.Purpose.INVITE, tenancy.apartment)


def set_access_revoked(tenancy: Tenancy, revoked: bool) -> Tenancy:
    """Cut a former tenant off the apartment (or restore the access).

    Without any other access left the person can no longer get a Magic Link and every session
    of theirs ends at once.
    """
    if tenancy.role == Tenancy.Role.OWNER_RESIDENT:
        raise ApiError(400, "owner_tenancy", "The owner's own access cannot be revoked")
    if tenancy.status != Tenancy.Status.ARCHIVED:
        raise ApiError(409, "tenancy_not_archived", "Only an archived tenancy can be cut off")
    tenancy.access_revoked = revoked
    tenancy.access_revoked_at = timezone.now() if revoked else None
    with transaction.atomic():
        tenancy.save(update_fields=["access_revoked", "access_revoked_at"])
        if revoked and is_locked_out(tenancy.user):
            end_sessions(tenancy.user)
    return tenancy
