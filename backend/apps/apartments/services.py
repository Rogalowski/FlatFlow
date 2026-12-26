"""Business rules of apartments, rooms and stays: weights, overlaps, handover and revoked access."""

import io
import logging
import warnings
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal
from smtplib import SMTPException
from typing import Any
from uuid import uuid4

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, Q, QuerySet
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.accounts.colors import ensure_apartment_user_color
from apps.accounts.models import MagicLoginToken, User
from apps.accounts.services import (
    check_rate_limit,
    count_invitation,
    create_person,
    end_sessions,
    give_account,
    refuse_demo,
    send_approval_code,
    send_link,
    use_approval_code,
)
from apps.apartments import payments
from apps.apartments.access import Membership, cut_off, is_locked_out, may_create_apartment
from apps.apartments.models import (
    Apartment,
    ApartmentKind,
    ApartmentModule,
    OwnershipTransfer,
    Room,
    Tenancy,
)
from apps.apartments.schemas import (
    ApartmentIn,
    RemoveIn,
    ReplaceIn,
    TenancyCreateIn,
    TransferIn,
)
from apps.cleaning.models import CleaningTaskAssignment
from apps.cleaning.services import end_swaps_of
from apps.core.allocation import allocate
from apps.core.errors import ApiError
from apps.notifications.models import Notification
from apps.notifications.services import notify, notify_members
from apps.utilities.models import UtilityParticipantShare
from apps.utilities.services.billing import PUBLISHED_STATES

Event = Notification.Event

logger = logging.getLogger(__name__)

WEIGHT_QUANTUM = Decimal("0.0001")
APARTMENTS_PER_OWNER = 50  # enough for a landlord; a script could fill the disk with cover photos
COVER_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
COVER_SAVE: dict[str, dict[str, Any]] = {
    "JPEG": {"quality": 85, "optimize": True},
    "PNG": {"optimize": True},
    "WEBP": {"quality": 85},
}
COVER_MAX_SIDE = 2400  # px: a cover never shows larger
# A JPEG (what phones write) is decoded at a reduced scale, the others only whole: a WebP of 40
# million pixels, a file of 70 kB, would take 850 MB of memory (S27 of docs/SECURITY_AUDIT.md)
COVER_MAX_PIXELS = {"JPEG": 40_000_000, "PNG": 12_500_000, "WEBP": 12_500_000}
# Words of the ACTIVITY details about stays (G5 of stage 6)
WORDS = {
    "pl": {"room": "Pokój", "from": "Od", "until": "Do"},
    "en": {"room": "Room", "from": "From", "until": "Until"},
}
# The room made with a family's or a shared apartment (stage 13)
FIRST_ROOM = {
    ApartmentKind.FAMILY: {"pl": "Dom", "en": "Home"},
    ApartmentKind.SHARED: {"pl": "Pokój 1", "en": "Room 1"},
}


# --- Apartments --------------------------------------------------------------------------------


def create_apartment(user: User, data: ApartmentIn, today: date) -> Apartment:
    """In private mode only staff and existing owners create apartments, not invited tenants.
    A family's and a shared apartment starts with one room (weight 1.0000) and its creator
    living there: in a family from 1 January (earlier bills of the year can be typed in), among
    flatmates from the first day of the month. A rental starts empty."""
    if not may_create_apartment(user):
        raise ApiError(403, "apartment_creation_not_allowed", "Only owners can create apartments")
    if user.owned_apartments.count() >= APARTMENTS_PER_OWNER:
        raise ApiError(409, "apartment_limit", "Too many apartments of one owner")
    with transaction.atomic():
        apartment = Apartment.objects.create(owner=user, **data.model_dump())
        if apartment.kind in FIRST_ROOM:
            room = _first_room(apartment, user.preferred_language)
            start = today.replace(day=1)
            if apartment.is_family:
                start = start.replace(month=1)
            _new_tenancy(room, user, start, None, None, today)
    return apartment


def _first_room(apartment: Apartment, language: str) -> Room:
    names = FIRST_ROOM[ApartmentKind(apartment.kind)]
    return Room.objects.create(
        apartment=apartment, name=names.get(language, names["pl"]), cost_weight=Decimal(1)
    )


def update_apartment(
    user: User, apartment: Apartment, changes: dict[str, Any], today: date
) -> Apartment:
    """The settings. Money owed must not get out of sight: a change to a family (no shares) or
    switching the bills off waits until they are paid (409 ``unpaid_shares``). The other way,
    a person without an account would get bills nobody reads: first an invitation or the end of
    the stay (409 ``people_without_account``). In a rental only the owner edits, so the managers
    lose the role for good, not until the next change. A family does not see the rooms: without one
    it gets its first. New payment details need the code from the owner's mail (``payments``);
    that refusal comes last, so nobody waits for a code in vain."""
    code = changes.pop("payment_code", "")
    details = payments.new_details(apartment, changes)
    changes = {f: value for f, value in changes.items() if f not in payments.FIELDS}
    approved = details is None or not payments.needs_code(apartment)
    if details is not None and not approved and code:
        payments.approve(user, apartment, details, code)
        approved = True
    kind = changes.get("kind", apartment.kind)
    with transaction.atomic():
        _lock(apartment.pk)
        if not Apartment.objects.filter(pk=apartment.pk, owner=apartment.owner_id).exists():
            # Handed over in the meantime: the old owner's account must not come back
            raise ApiError(409, "transfer_stale", "The apartment has another owner now")
        hides = (kind == ApartmentKind.FAMILY and not apartment.is_family) or (
            apartment.uses(ApartmentModule.BILLING)
            and ApartmentModule.BILLING not in changes.get("modules", apartment.modules)
        )
        if hides and _unpaid_shares(apartment).exists():
            raise ApiError(409, "unpaid_shares", "There are bills not paid in full")
        if apartment.is_family and kind != ApartmentKind.FAMILY:
            living = _not_ended(apartment.tenancies.all(), timezone.localdate())
            if living.filter(user__has_account=False, user__invited_email="").exists():
                raise ApiError(409, "people_without_account", "Somebody has no e-mail address")
        if not approved:
            raise ApiError(409, "payment_code_required", "New payment details need a mailed code")
        changes |= details or {}
        for field, value in changes.items():
            setattr(apartment, field, value)
        apartment.save(update_fields=list(changes))
        if kind == ApartmentKind.RENTAL:
            apartment.tenancies.update(manages=[])
        if apartment.is_family and not apartment.rooms.filter(is_active=True).exists():
            _first_room(apartment, apartment.owner.preferred_language)
    if details is not None:
        payments.tell(user, apartment, _unpaid_shares(apartment), today)
    return apartment


def _unpaid_shares(apartment: Apartment) -> QuerySet[UtilityParticipantShare]:
    """Published shares not paid in full, and those of a reopened month paid in part."""
    Share = UtilityParticipantShare
    return Share.objects.filter(billing_period__apartment=apartment).filter(
        Q(payment_status=Share.PaymentStatus.PARTIAL)
        | Q(payment_status=Share.PaymentStatus.UNPAID, billing_period__status__in=PUBLISHED_STATES)
    )


def _lock(apartment_id: int) -> None:
    """Serialize the checks-then-writes of one apartment (weights, overlapping stays)."""
    Apartment.objects.select_for_update().filter(pk=apartment_id).first()


def _locked(tenancy: Tenancy) -> Tenancy:
    """The stay read again under the lock of its apartment: in the meantime the person may have
    joined, with this record or with another account (``accounts.joining``)."""
    _lock(tenancy.apartment_id)
    return get_tenancy(tenancy.apartment, tenancy.pk)


def is_kept(apartment: Apartment) -> bool:
    """An apartment with history (bills, purchases) or with somebody else is never deleted. The
    owner's own stay and people without an account (added by name only, or not joined yet) do not
    count: a trial apartment can go."""
    others = apartment.tenancies.exclude(user=apartment.owner_id).filter(user__has_account=True)
    return (
        others.exists() or apartment.billing_periods.exists() or apartment.shared_expenses.exists()
    )


def delete_apartment(apartment: Apartment) -> None:
    """Only an apartment that is not kept (``is_kept``) can go, with the owner's stay and the
    people without accounts; the cover file goes after the row is gone for good."""
    if is_kept(apartment):
        raise ApiError(409, "apartment_has_tenancies", "The apartment has tenancies or bills")
    cover, storage = apartment.cover_image.name, apartment.cover_image.storage
    try:
        with transaction.atomic():
            _lock(apartment.pk)
            apartment.cleaning_slots.all().delete()  # its duties protect their duty types
            nameless = User.objects.filter(tenancies__apartment=apartment, has_account=False)
            people = list(nameless.values_list("pk", flat=True))
            apartment.tenancies.filter(Q(user=apartment.owner) | Q(user__in=people)).delete()
            apartment.delete()
            User.objects.filter(pk__in=people).delete()
            if cover:
                transaction.on_commit(lambda: storage.delete(cover))
    except ProtectedError as exc:  # a row added between the check and the delete
        raise ApiError(
            409, "apartment_has_tenancies", "The apartment has tenancies or bills"
        ) from exc


def set_cover(apartment: Apartment, upload: UploadedFile[bytes]) -> None:
    """Replace the cover image under a random file name; the file is drawn again from its
    pixels (B4 of stage 9), so nothing of the upload but the picture is kept."""
    refuse_demo(apartment.owner)
    if upload.size is None or upload.size > settings.COVER_IMAGE_MAX_BYTES:
        raise ApiError(400, "image_too_large", "The image is larger than 5 MB")
    data, extension = _redrawn(upload)
    apartment.cover_image.delete(save=False)
    apartment.cover_image.save(f"{uuid4().hex}.{extension}", ContentFile(data), save=True)


def _redrawn(upload: UploadedFile[bytes]) -> tuple[bytes, str]:
    """A JPEG / PNG / WebP saved anew: turned upright by its EXIF orientation, at most
    ``COVER_MAX_SIDE`` px on its longer side, without EXIF (place, camera, time). More than
    ``COVER_MAX_PIXELS`` pixels (or a decompression bomb) = 400 ``image_dimensions``."""
    upload.seek(0)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(upload, formats=list(COVER_FORMATS)) as original:
                kind = original.format or ""
                if kind not in COVER_FORMATS:
                    raise ApiError(400, "invalid_image", "Only JPEG, PNG and WebP are accepted")
                if original.width * original.height > COVER_MAX_PIXELS[kind]:
                    raise ApiError(400, "image_dimensions", "The image has too many pixels")
                scale = COVER_MAX_SIDE / max(original.size)
                if scale < 1:  # before it is turned upright: that makes a second copy
                    width, height = (max(1, round(side * scale)) for side in original.size)
                    original.thumbnail((width, height), reducing_gap=1.0)
                image = ImageOps.exif_transpose(original)
                if kind == "JPEG" and image.mode not in ("RGB", "L"):
                    image = image.convert("RGB")
                elif kind == "WEBP" and image.mode not in ("RGB", "RGBA"):
                    image = image.convert("RGBA")
                # What saving copies from the upload: a JPEG its comment, a PNG its colour profile
                for kept in ("exif", "comment", "icc_profile"):
                    image.info.pop(kept, None)
                buffer = io.BytesIO()
                image.save(buffer, kind, **COVER_SAVE[kind])
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ApiError(400, "image_dimensions", "The image has too many pixels") from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise ApiError(400, "invalid_image", "The file is not an image") from exc
    return buffer.getvalue(), COVER_FORMATS[kind]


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
    """All rooms (weights, base rents) for the owner and the managers of the bills, the
    participant's own rooms otherwise."""
    rooms = membership.apartment.rooms.all()
    if membership.can_manage(ApartmentModule.BILLING):
        return rooms
    return rooms.filter(tenancies__user=user).distinct()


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
    """All stays, also past and future ones, for the owner and the managers of the bills (parts of
    a month) and of the rota (weeks ahead). A participant living here sees their own stays and the
    active co-tenants; a former tenant only their own history."""
    tenancies = membership.apartment.tenancies.select_related("room", "user", "apartment")
    if membership.manages & {ApartmentModule.BILLING, ApartmentModule.CLEANING}:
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
    room: Room,
    user: User,
    start: date,
    end: date | None,
    rent: Decimal | None,
    today: date,
    manages: Iterable[str] = (),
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
        manages=list(manages) if role == Tenancy.Role.TENANT else [],
    )
    return save_tenancy(tenancy, today)


def _person(apartment: Apartment, data: TenancyCreateIn | ReplaceIn) -> User:
    """The new resident: the owner, somebody who lives or lived in an apartment of this owner, or
    a new person who joins by accepting the invitation (``accounts.joining``). The answer does not
    tell whether the typed address has an account. A tenant of a rental needs a last name and a
    phone (D6 of stage 13); only in a family a person may come without an e-mail (D5): a name, no
    account. In the demo (stage 14) the typed address is neither looked up nor kept."""
    owner, demo = apartment.owner, apartment.owner.demo
    if data.email is None:
        if not apartment.is_family:
            raise ApiError(400, "email_required", "An e-mail address is needed")
        return create_person(data.display_name, data.preferred_language, demo)
    tenant = data.email != owner.email
    if apartment.kind == ApartmentKind.RENTAL and tenant and not (data.last_name and data.phone):
        raise ApiError(400, "person_data_required", "A tenant needs a last name and a phone")
    if not tenant:
        return owner
    if demo is None:
        invited = User.objects.filter(invited_email=data.email, tenancies__apartment=apartment)
        known = User.objects.filter(email=data.email, tenancies__apartment__owner=owner)
        if found := invited.first() or known.first():
            return found
    return create_person(
        data.display_name,
        data.preferred_language,
        demo,
        has_account=demo is not None,
        last_name=data.last_name or "",
        phone=data.phone or "",
        invited_email=data.email if demo is None else "",
    )


def _check_managers(apartment: Apartment, manages: Iterable[str] | None) -> None:
    if manages and apartment.kind == ApartmentKind.RENTAL:
        raise ApiError(400, "no_managers_in_rental", "In a rental only the owner edits")


def add_tenancy(apartment: Apartment, data: TenancyCreateIn, today: date) -> Tenancy:
    """New stay of a person (``_person``) in a room, with an invitation."""
    _check_managers(apartment, data.manages)
    room = apartment.rooms.filter(pk=data.room_id).first()
    if room is None:
        raise ApiError(404, "not_found", "Room not found")
    rent = data.monthly_rent if "monthly_rent" in data.model_fields_set else room.base_rent_monthly
    with transaction.atomic():
        _lock(apartment.pk)  # one address added twice at the same time is one person
        user = _person(apartment, data)
        tenancy = _new_tenancy(
            room, user, data.start_date, data.end_date, rent, today, data.manages
        )
        invites = data.send_invite and _counted(tenancy)
    if invites:
        _invite_after_commit(user, apartment)
    _tell(tenancy, "TENANCY_STARTED", tenancy.start_date, today)
    return tenancy


def _tell(tenancy: Tenancy, kind: str, day: date, today: date) -> None:
    """``ACTIVITY`` to the others (G5 of stage 6): someone moves in or out (no rents). A stay
    starting later is not announced: co-tenants do not see future stays (``visible_tenancies``)."""
    if kind == "TENANCY_STARTED" and tenancy.start_date > today:
        return
    apartment = tenancy.apartment

    def context(language: str) -> dict[str, str]:
        words = WORDS.get(language, WORDS["pl"])
        when = words["from"] if kind == "TENANCY_STARTED" else words["until"]
        details = f"{words['room']}: {tenancy.room.name}\n{when}: {day:%d.%m.%Y}"
        return {"label": tenancy.user.display_name, "details": details}

    notify_members(
        apartment,
        apartment.owner,
        kind,
        context,
        day=today,
        related=tenancy,
        action_url=f"/apartments/{apartment.pk}",
        subject=tenancy.user,
    )


def update_tenancy(tenancy: Tenancy, changes: dict[str, Any], today: date) -> Tenancy:
    """Dates, rent and the parts the person manages; the owner may also fill an empty last name or
    phone of the person (K9 of stage 7), never overwrite one (409 ``profile_field_set``). The data
    of a person without an account (D5 of stage 13) is what the owner typed in, so he corrects it;
    a new ``email`` invites them."""
    _check_managers(tenancy.apartment, changes.get("manages"))
    email = changes.pop("email", None)
    profile = {f: changes.pop(f) for f in ("display_name", "last_name", "phone") if f in changes}
    with transaction.atomic():
        tenancy = _locked(tenancy)
        if profile and tenancy.user.removed_at is not None:  # the anonymization stays (K6)
            raise ApiError(409, "account_removed", "The account was deleted")
        if tenancy.user.has_account and any(getattr(tenancy.user, field) for field in profile):
            raise ApiError(409, "profile_field_set", "Only the person changes a filled field")
        if email is not None:
            if tenancy.user.has_account:
                raise ApiError(409, "email_set", "Only the person changes their e-mail")
            if tenancy.status == Tenancy.Status.ARCHIVED:
                raise ApiError(409, "tenancy_archived", "The tenancy is archived")
            _set_email(tenancy, email)
        old_end = tenancy.end_date
        for field, value in changes.items():
            setattr(tenancy, field, value)
        if profile:
            for field, value in profile.items():
                setattr(tenancy.user, field, value)
            tenancy.user.save(update_fields=list(profile))
        saved = save_tenancy(tenancy, today)
        new_end = saved.end_date
        if new_end is not None and (old_end is None or new_end < old_end):
            _leave_duties(saved, new_end)  # an earlier end: the later duties go too (H8)
        invites = email is not None and _counted(saved)
    if invites:
        _invite_after_commit(saved.user, saved.apartment)
    return saved


def _set_email(tenancy: Tenancy, email: str) -> None:
    """The address to invite a person without an account to; the links mailed to the one before
    stop working. In the demo the person gets the account at once."""
    person, apartment = tenancy.user, tenancy.apartment
    if person.demo_id is not None:
        give_account(person, email)
        return
    here = apartment.tenancies.exclude(user=person).filter(
        Q(user__email=email) | Q(user__invited_email=email)
    )
    if email == apartment.owner.email or here.exists():
        raise ApiError(409, "email_taken", "Somebody in the apartment has this address")
    person.invited_email = email
    person.save(update_fields=["invited_email"])
    person.magic_tokens.all().delete()


def archive_tenancy(tenancy: Tenancy, end_date: date, today: date) -> Tenancy:
    with transaction.atomic():
        tenancy = _locked(tenancy)
        if tenancy.status == Tenancy.Status.ARCHIVED:
            raise ApiError(409, "tenancy_archived", "The tenancy is already archived")
        tenancy.end_date = end_date
        tenancy.status = Tenancy.Status.ARCHIVED
        saved = save_tenancy(tenancy, today)
        _leave_duties(saved, end_date)
    _tell(saved, "TENANCY_ENDED", end_date, today)
    return saved


def _leave_duties(tenancy: Tenancy, end: date) -> None:
    """The person leaves the cleaning duties not ticked off after the stay (H8 of stage 10),
    unless another stay of theirs here covers that day; a duty left without anyone goes. His
    waiting swaps in the apartment end first (a duty handed to him goes back to the giver)."""
    user, apartment = tenancy.user, tenancy.apartment
    end_swaps_of(user, apartment, after=end)
    others = apartment.tenancies.filter(user=user).exclude(pk=tenancy.pk)
    later = CleaningTaskAssignment.objects.filter(
        schedule_slot__apartment=apartment,
        assigned_users=user,
        status=CleaningTaskAssignment.Status.PENDING,
    ).filter(
        Q(assigned_date__gt=end) | Q(assigned_date__isnull=True, schedule_slot__week_start__gt=end)
    )
    for duty in later.select_related("schedule_slot"):
        day = duty.assigned_date or duty.schedule_slot.week_start
        living = others.filter(start_date__lte=day).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=day)
        )
        if living.exists():
            continue
        duty.assigned_users.remove(user)
        if not duty.assigned_users.exists():
            duty.delete()


def remove_person(tenancy: Tenancy, data: RemoveIn, today: date) -> Tenancy:
    """H8 of stage 10, "remove from the apartment": end the stay and cut the access off, in
    one go. Nothing is deleted: bills and history stay. A stay that has not started is not
    ended this way (it would count one day): its dates change instead. The cut-off comes only
    with an end today or earlier (later: end the stay now, cut off once it is over)."""
    if tenancy.status != Tenancy.Status.ARCHIVED and tenancy.start_date > today:
        raise ApiError(409, "tenancy_not_started", "Change the dates of a stay not started yet")
    end = data.end_date or today
    if data.revoke_access and tenancy.status != Tenancy.Status.ARCHIVED and end > today:
        raise ApiError(400, "removal_in_future", "The access can be cut off from today at most")
    with transaction.atomic():
        if tenancy.status != Tenancy.Status.ARCHIVED:
            tenancy = archive_tenancy(tenancy, end, today)
        owner_stay = tenancy.user_id == tenancy.apartment.owner_id
        if data.revoke_access and not owner_stay and not tenancy.access_revoked:
            tenancy = set_access_revoked(tenancy, True)
    return tenancy


def replace_tenancy(tenancy: Tenancy, data: ReplaceIn, today: date) -> tuple[Tenancy, Tenancy]:
    """Handover: archive the stay and move the new person into the same room."""
    room = tenancy.room
    start = data.start_date or data.end_date + timedelta(days=1)
    rent = data.monthly_rent if "monthly_rent" in data.model_fields_set else room.base_rent_monthly
    with transaction.atomic():
        tenancy = archive_tenancy(tenancy, data.end_date, today)
        user = _person(room.apartment, data)
        new = _new_tenancy(room, user, start, None, rent, today)
        invites = data.send_invite and _counted(new)
    if invites:
        _invite_after_commit(user, room.apartment)
    _tell(new, "TENANCY_STARTED", start, today)
    return tenancy, new


def _has_address(user: User) -> bool:
    return user.has_account or user.invited_email != ""


def _counted(tenancy: Tenancy) -> bool:
    """Is there somebody to invite (nobody in the demo)? Then it counts towards the owner's daily
    limit (429 ``invite_limit``)."""
    user = tenancy.user
    if tenancy.role != Tenancy.Role.TENANT or user.demo_id is not None or not _has_address(user):
        return False
    count_invitation(tenancy.apartment.owner)
    return True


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
    if tenancy.user_id == tenancy.apartment.owner_id:
        raise ApiError(400, "owner_tenancy", "The owner needs no invitation")
    refuse_demo(tenancy.user)
    if not _has_address(tenancy.user):
        raise ApiError(400, "email_required", "Add the person's e-mail address first")
    since = timezone.now() - timedelta(minutes=settings.MAGIC_LINK_RATE_WINDOW_MINUTES)
    recent = tenancy.user.magic_tokens.filter(
        purpose=MagicLoginToken.Purpose.INVITE, created_at__gte=since
    )
    if recent.count() >= settings.MAGIC_LINK_RATE_PER_EMAIL:
        raise ApiError(429, "rate_limited", "Too many invitations, try again later")
    with transaction.atomic():
        tenancy = _locked(tenancy)
        count_invitation(tenancy.apartment.owner)
    send_link(tenancy.user, MagicLoginToken.Purpose.INVITE, tenancy.apartment)


def set_access_revoked(tenancy: Tenancy, revoked: bool) -> Tenancy:
    """Cut a former tenant off the apartment (or restore the access).

    Without any other access left the person can no longer get a Magic Link and every session
    of theirs ends at once (not with public signup: ``is_locked_out``).
    """
    if tenancy.user_id == tenancy.apartment.owner_id:  # by person, not the stay's old role
        raise ApiError(400, "owner_tenancy", "The owner's own access cannot be revoked")
    if tenancy.status != Tenancy.Status.ARCHIVED:
        raise ApiError(409, "tenancy_not_archived", "Only an archived tenancy can be cut off")
    with transaction.atomic():
        tenancy = _locked(tenancy)
        tenancy.access_revoked = revoked
        tenancy.access_revoked_at = timezone.now() if revoked else None
        tenancy.save(update_fields=["access_revoked", "access_revoked_at"])
        if revoked:
            # Earlier stays here (another room) would keep the apartment open to them
            tenancy.apartment.tenancies.filter(
                user=tenancy.user, status=Tenancy.Status.ARCHIVED, access_revoked=False
            ).update(access_revoked=True, access_revoked_at=tenancy.access_revoked_at)
        if tenancy.user_id in cut_off(tenancy.apartment):
            # Waiting cleaning swaps of the person there end, as with a deleted account: the
            # other side must not accept a swap with someone who no longer sees the apartment
            end_swaps_of(tenancy.user, tenancy.apartment)
            # A waiting offer would still let them take the apartment over
            tenancy.apartment.transfers.filter(
                status=OwnershipTransfer.Status.PENDING, to_user__email=tenancy.user.mail_address
            ).update(status=OwnershipTransfer.Status.CANCELLED, responded_at=timezone.now())
        if revoked and is_locked_out(tenancy.user):
            end_sessions(tenancy.user)
    logger.info(
        "Security: access of user %s to apartment %s %s",
        tenancy.user_id,
        tenancy.apartment_id,
        "revoked" if revoked else "restored",
    )
    return tenancy


# --- Ownership transfer (K5 of stage 7) --------------------------------------------------------

TRANSFERS_PER_DAY = 5


def _check_offer(apartment: Apartment, owner: User, email: str) -> None:
    """What refuses an offer before anything about the address: a waiting offer or the daily limit
    must not tell whether an account exists."""
    refuse_demo(owner)
    if email == owner.email:
        raise ApiError(400, "transfer_to_self", "The apartment is already yours")
    if apartment.transfers.filter(status=OwnershipTransfer.Status.PENDING).exists():
        raise ApiError(409, "transfer_pending", "An offer is already waiting")
    since = timezone.now() - timedelta(days=1)
    if OwnershipTransfer.objects.filter(from_user=owner, created_at__gte=since).count() >= (
        TRANSFERS_PER_DAY
    ):
        raise ApiError(429, "rate_limited", "Too many transfer offers today")


def request_transfer_code(apartment: Apartment, owner: User, email: str, ip: str) -> None:
    """Mail the owner the code for offering the apartment to ``email`` (G20 of stage 16): whoever
    sits down at his unlocked computer could give the apartment to himself. Every attempt counts:
    3 per 10 minutes, so an offer has the same limit. An address nobody may hand it to is refused
    only with the code: here the answer would let anybody look for such accounts."""
    _check_offer(apartment, owner, email)
    check_rate_limit(f"transfer:{owner.pk}", ip)
    send_approval_code(
        owner,
        apartment,
        MagicLoginToken.Purpose.OFFER,
        [email],
        "transfer_code",
        {"recipient_email": email},
    )


def offer_transfer(apartment: Apartment, owner: User, data: TransferIn) -> OwnershipTransfer:
    """Offer the apartment to the account with ``data.email`` (a new one is made with the
    person's name), with the code from the owner's mail; it moves when that person accepts. One
    waiting offer per apartment. The answer does not tell whether the address had an account."""
    _check_offer(apartment, owner, data.email)
    use_approval_code(owner, apartment, MagicLoginToken.Purpose.OFFER, [data.email], data.code)
    recipient = User.objects.filter(email=data.email).first()
    if recipient is not None and not (
        recipient.is_active and recipient.has_account and recipient.demo_id is None
    ):
        raise ApiError(400, "transfer_inactive_user", "The account cannot take the apartment")
    try:
        with transaction.atomic():
            recipient = recipient or User.objects.create_user(
                data.email,
                display_name=data.display_name,
                preferred_language=data.preferred_language,
                last_name=data.last_name or "",
                phone=data.phone or "",
            )
            transfer = OwnershipTransfer.objects.create(
                apartment=apartment, from_user=owner, to_user=recipient
            )
    except IntegrityError as exc:  # one PENDING per apartment (constraint)
        raise ApiError(409, "transfer_pending", "An offer is already waiting") from exc
    notify(
        recipient,
        Event.OWNERSHIP_OFFERED,
        {"owner": owner.display_name, "apartment_name": apartment.name},
        apartment=apartment,
        related=transfer,
        action_url="/notifications",
        email=True,
    )
    return transfer


def transfers_of(user: User) -> QuerySet[OwnershipTransfer]:
    """Waiting offers the user made or got."""
    return (
        OwnershipTransfer.objects.filter(status=OwnershipTransfer.Status.PENDING)
        .filter(Q(from_user=user) | Q(to_user=user))
        .select_related("apartment", "from_user", "to_user")
    )


def _pending(user: User, transfer_id: int, *, to: bool) -> OwnershipTransfer:
    side = {"to_user": user} if to else {"from_user": user}
    transfer = transfers_of(user).filter(pk=transfer_id, **side).first()
    if transfer is None:
        raise ApiError(404, "not_found", "Not found")
    return transfer


def _close(transfer: OwnershipTransfer, status: str) -> None:
    """Close a waiting offer exactly once: a withdrawal, a deleted account or another answer in
    between makes it 404 (a conditional update, under the apartment lock)."""
    now = timezone.now()
    closed = OwnershipTransfer.objects.filter(
        pk=transfer.pk, status=OwnershipTransfer.Status.PENDING
    ).update(status=status, responded_at=now)
    if not closed:
        raise ApiError(404, "not_found", "Not found")
    transfer.status, transfer.responded_at = status, now


def cancel_transfer(user: User, transfer_id: int) -> OwnershipTransfer:
    transfer = _pending(user, transfer_id, to=False)
    with transaction.atomic():
        _lock(transfer.apartment_id)
        _close(transfer, OwnershipTransfer.Status.CANCELLED)
    return transfer


def respond_transfer(user: User, transfer_id: int, accept: bool, today: date) -> OwnershipTransfer:
    """Accepted: the recipient owns the apartment; the payment details are cleared (they were
    the old owner's); stays get the owner role right; bills and payments stay as they are."""
    transfer = _pending(user, transfer_id, to=True)
    apartment = transfer.apartment
    with transaction.atomic():
        _lock(apartment.pk)
        # The recipient's row too: deleting his account in the meantime waits for this
        User.objects.select_for_update().filter(pk=user.pk).first()
        apartment.refresh_from_db()
        if accept and apartment.owner_id != transfer.from_user_id:  # moved in the meantime
            raise ApiError(409, "transfer_stale", "The apartment has another owner now")
        _close(
            transfer,
            OwnershipTransfer.Status.ACCEPTED if accept else OwnershipTransfer.Status.REJECTED,
        )
        if accept:
            _hand_over(apartment, transfer.from_user, user, today)
    if accept:
        logger.info(
            "Security: apartment %s handed over from user %s to user %s",
            apartment.pk,
            transfer.from_user_id,
            user.pk,
        )
    notify(
        transfer.from_user,
        Event.OWNERSHIP_DECIDED,
        {
            # Who refuses stays an address: the owner may not know the person
            "recipient_name": user.display_name if accept else user.email,
            "apartment_name": apartment.name,
            "accepted": accept,
        },
        apartment=apartment,
        related=transfer,
        action_url=f"/apartments/{apartment.pk}" if not accept else "/",
        email=True,
        obligatory=accept,  # somebody else at his computer could switch the category off first
    )
    if accept:
        notify_members(
            apartment,
            user,
            "OWNERSHIP_CHANGED",
            lambda language: {"label": user.display_name, "details": ""},
            day=today,
            related=apartment,
            action_url=f"/apartments/{apartment.pk}",
            subject=transfer.from_user,
        )
    return transfer


def _hand_over(apartment: Apartment, old: User, new: User, today: date) -> None:
    apartment.owner = new
    apartment.bank_account_iban = ""
    apartment.bank_recipient_name = ""
    apartment.blik_phone = ""
    apartment.transfer_title_template = ""
    apartment.save(
        update_fields=[
            "owner",
            "bank_account_iban",
            "bank_recipient_name",
            "blik_phone",
            "transfer_title_template",
        ]
    )
    # The role follows who owns the apartment, for every stay (also the archived ones: the
    # old owner can then be cut off). The new owner pays no rent to himself
    apartment.tenancies.filter(user=old).update(role=Tenancy.Role.TENANT, manages=[])
    apartment.tenancies.filter(user=new).update(role=Tenancy.Role.OWNER_RESIDENT, manages=[])
    _not_ended(apartment.tenancies.filter(user=new), today).update(monthly_rent=None)
    ensure_apartment_user_color(new, apartment)
