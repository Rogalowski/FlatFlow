import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, ClassVar

from django.utils import timezone
from ninja import Schema
from pydantic import AfterValidator, Field, StringConstraints

from apps.accounts.models import Language
from apps.accounts.naming import person_name, viewer_language
from apps.accounts.schemas import DisplayName, Email, LastName, MailCode
from apps.accounts.schemas import Phone as PersonPhone
from apps.apartments.models import (
    Apartment,
    ApartmentKind,
    ApartmentModule,
    OwnershipTransfer,
    Room,
    Tenancy,
)
from apps.core.schemas import AreaM2, Money, PatchSchema, Weight


def _iban(value: str) -> str:
    """Normalized IBAN (no spaces, upper case; 26 digits get the PL prefix), mod-97 checked."""
    iban = re.sub(r"\s+", "", value).upper()
    if not iban:
        return ""
    if re.fullmatch(r"\d{26}", iban):
        iban = "PL" + iban
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", iban):
        raise ValueError("invalid IBAN")
    if int("".join(str(int(char, 36)) for char in iban[4:] + iban[:4])) % 97 != 1:
        raise ValueError("invalid IBAN checksum")
    return iban


def _phone(value: str) -> str:
    phone = re.sub(r"[\s-]+", "", value)
    if phone and not re.fullmatch(r"\+?\d{9,15}", phone):
        raise ValueError("invalid phone number")
    return phone


def _text(max_length: int, min_length: int = 0) -> Any:
    return StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)


ApartmentName = Annotated[str, _text(120, 1)]
Address = Annotated[str, _text(255)]
BillingDay = Annotated[int, Field(ge=1, le=28)]
DueDays = Annotated[int, Field(ge=0, le=60)]
Iban = Annotated[str, AfterValidator(_iban)]
RecipientName = Annotated[str, _text(140)]
Phone = Annotated[str, AfterValidator(_phone)]
TitleTemplate = Annotated[str, _text(140)]
RoomName = Annotated[str, _text(80, 1)]
SortOrder = Annotated[int, Field(ge=0, le=1000)]
# In the app's order, each once. ``Parts``: what a manager edits (none: an ordinary resident)
Parts = Annotated[
    list[ApartmentModule],
    AfterValidator(lambda chosen: [m for m in ApartmentModule if m in chosen]),
]
Modules = Annotated[Parts, Field(min_length=1)]


class ApartmentIn(Schema):
    name: ApartmentName
    kind: ApartmentKind = ApartmentKind.RENTAL
    modules: Modules = Field(default_factory=lambda: list(ApartmentModule))
    address: Address = ""
    billing_day: BillingDay = 2
    default_payment_due_days: DueDays = 7
    rent_proration_mode: Apartment.RentProration = Apartment.RentProration.BY_MONTH_DAYS
    theme_preset: Apartment.Theme = Apartment.Theme.MODERN_TOWER
    bank_account_iban: Iban = ""
    bank_recipient_name: RecipientName = ""
    blik_phone: Phone = ""
    transfer_title_template: TitleTemplate = ""
    residents_see: Apartment.ResidentsSee = Apartment.ResidentsSee.NONE


class PaymentDetailsIn(PatchSchema):
    """The payment details to approve with a code; an omitted one stays as it is."""

    bank_account_iban: Iban | None = None
    bank_recipient_name: RecipientName | None = None
    blik_phone: Phone | None = None


class ApartmentPatch(PatchSchema):
    """``payment_code``: from the owner's mailbox (``/payment-code/``), for new payment details."""

    name: ApartmentName | None = None
    kind: ApartmentKind | None = None
    modules: Modules | None = None
    address: Address | None = None
    billing_day: BillingDay | None = None
    default_payment_due_days: DueDays | None = None
    rent_proration_mode: Apartment.RentProration | None = None
    theme_preset: Apartment.Theme | None = None
    bank_account_iban: Iban | None = None
    bank_recipient_name: RecipientName | None = None
    blik_phone: Phone | None = None
    transfer_title_template: TitleTemplate | None = None
    residents_see: Apartment.ResidentsSee | None = None
    payment_code: MailCode | None = None


class ApartmentOut(Schema):
    id: int
    name: str
    kind: ApartmentKind
    modules: list[ApartmentModule]
    address: str
    billing_day: int
    default_payment_due_days: int
    rent_proration_mode: str
    currency: str
    theme_preset: str
    cover_image_url: str | None
    bank_account_iban: str
    bank_recipient_name: str
    blik_phone: str
    transfer_title_template: str
    residents_see: Apartment.ResidentsSee
    owner_name: str
    is_owner: bool
    created_at: datetime

    @staticmethod
    def resolve_cover_image_url(obj: Apartment) -> str | None:
        return obj.cover_image.url if obj.cover_image else None

    @staticmethod
    def resolve_owner_name(obj: Apartment, context: dict[str, Any]) -> str:
        return person_name(obj.owner, viewer_language(context))

    @staticmethod
    def resolve_is_owner(obj: Apartment, context: dict[str, Any]) -> bool:
        return bool(obj.owner_id == context["request"].user.pk)


class RoomIn(Schema):
    name: RoomName
    area_m2: AreaM2 | None = None
    cost_weight: Weight = Decimal("0")
    auto_weight_from_area: bool = False
    base_rent_monthly: Money | None = None
    sort_order: SortOrder = 0
    is_active: bool = True


class RoomPatch(PatchSchema):
    NULLABLE: ClassVar[frozenset[str]] = frozenset({"area_m2", "base_rent_monthly"})

    name: RoomName | None = None
    area_m2: AreaM2 | None = None
    cost_weight: Weight | None = None
    auto_weight_from_area: bool | None = None
    base_rent_monthly: Money | None = None
    sort_order: SortOrder | None = None
    is_active: bool | None = None


class RoomOut(Schema):
    id: int
    name: str
    area_m2: Decimal | None
    cost_weight: Decimal
    auto_weight_from_area: bool
    base_rent_monthly: Decimal | None
    sort_order: int
    is_active: bool

    @staticmethod
    def resolve_base_rent_monthly(obj: Room, context: dict[str, Any]) -> Decimal | None:
        """A family has no rents: one left from before the change of the kind is the owner's."""
        hidden = obj.apartment.is_family and context["request"].user.pk != obj.apartment.owner_id
        return None if hidden else obj.base_rent_monthly


class TenancyCreateIn(Schema):
    """New stay; ``monthly_rent`` omitted = the room's base rent, ``null`` = no rent. A tenant of
    a rental needs a last name and a phone, everybody outside a family an e-mail (D5, D6 of stage
    13). The person joins by accepting the invitation; an account they have already keeps its
    data."""

    room_id: int
    email: Email | None = None
    display_name: DisplayName
    last_name: LastName | None = None
    phone: PersonPhone | None = None
    preferred_language: Language = Language.PL
    start_date: date
    end_date: date | None = None
    monthly_rent: Money | None = None
    send_invite: bool = True
    manages: Parts = []


class TenancyPatch(PatchSchema):
    """``last_name`` / ``phone``: the owner fills an empty field of the person (K9). Of a person
    without an account, also one who has not accepted the invitation yet, he corrects every field:
    ``display_name``, and ``email``, which invites them to that address."""

    NULLABLE: ClassVar[frozenset[str]] = frozenset({"end_date", "monthly_rent"})

    start_date: date | None = None
    end_date: date | None = None
    monthly_rent: Money | None = None
    manages: Parts | None = None
    display_name: DisplayName | None = None
    email: Email | None = None
    last_name: LastName | None = None
    phone: PersonPhone | None = None


class ArchiveIn(Schema):
    end_date: date


class ReplaceIn(Schema):
    """Handover: the current stay ends on ``end_date``, the new person moves into the same room
    on ``start_date`` (default: the next day). ``monthly_rent`` as in ``TenancyCreateIn``."""

    end_date: date
    email: Email | None = None
    display_name: DisplayName
    last_name: LastName | None = None
    phone: PersonPhone | None = None
    preferred_language: Language = Language.PL
    start_date: date | None = None
    monthly_rent: Money | None = None
    send_invite: bool = True


class RevokeIn(Schema):
    revoked: bool = True


class RemoveIn(Schema):
    """Remove a person from the apartment (H8 of stage 10): the stay ends on ``end_date``
    (default today) and the access is cut off; the history and the bills stay."""

    end_date: date | None = None
    revoke_access: bool = True


def _sees_private(obj: Tenancy, context: dict[str, Any]) -> bool:
    return context["request"].user.pk in (obj.apartment.owner_id, obj.user_id)


def _sees_contact(obj: Tenancy, context: dict[str, Any]) -> bool:
    """E-mail, last name, phone: as ``_sees_private``, but a deleted account is anonymous
    (H7 of stage 10) and a person added by name only has nothing else."""
    user = obj.user
    has_contact = user.has_account or user.invited_email != ""
    return user.removed_at is None and has_contact and _sees_private(obj, context)


def _is_owner(obj: Tenancy, context: dict[str, Any]) -> bool:
    return bool(context["request"].user.pk == obj.apartment.owner_id)


class TenancyOut(Schema):
    """A stay. For a co-tenant the private fields are ``null``: e-mail, last name, phone and rent
    are visible to the owner and to the person themselves (the rent also when the owner shares
    rents with the residents, R1 of stage 8), the access flags only to the owner. A deleted
    account (``account_removed``) has no contact data for anybody, nor has a person without an
    account (``has_account``). ``invited``: such a person with an address, who has not joined yet;
    the owner sees what he typed in himself, never the data of an account with that address."""

    id: int
    room_id: int
    room_name: str
    user_id: int
    display_name: str
    color_hex: str
    email: str | None
    last_name: str | None
    phone: str | None
    role: str
    manages: list[ApartmentModule]
    has_account: bool
    invited: bool
    start_date: date
    end_date: date | None
    monthly_rent: Decimal | None
    status: str
    access_revoked: bool | None
    access_revoked_at: datetime | None
    account_removed: bool

    @staticmethod
    def resolve_account_removed(obj: Tenancy) -> bool:
        return obj.user.removed_at is not None

    @staticmethod
    def resolve_has_account(obj: Tenancy) -> bool:
        return obj.user.has_account

    @staticmethod
    def resolve_invited(obj: Tenancy) -> bool:
        return obj.user.invited_email != ""

    @staticmethod
    def resolve_room_name(obj: Tenancy) -> str:
        return obj.room.name

    @staticmethod
    def resolve_display_name(obj: Tenancy, context: dict[str, Any]) -> str:
        return person_name(obj.user, viewer_language(context))

    @staticmethod
    def resolve_color_hex(obj: Tenancy) -> str:
        return obj.user.color_hex

    @staticmethod
    def resolve_email(obj: Tenancy, context: dict[str, Any]) -> str | None:
        return (obj.user.invited_email or obj.user.email) if _sees_contact(obj, context) else None

    @staticmethod
    def resolve_last_name(obj: Tenancy, context: dict[str, Any]) -> str | None:
        return obj.user.last_name if _sees_contact(obj, context) else None

    @staticmethod
    def resolve_phone(obj: Tenancy, context: dict[str, Any]) -> str | None:
        return obj.user.phone if _sees_contact(obj, context) else None

    @staticmethod
    def resolve_monthly_rent(obj: Tenancy, context: dict[str, Any]) -> Decimal | None:
        if _sees_private(obj, context) or obj.apartment.residents_see_rents:
            return obj.monthly_rent
        return None

    @staticmethod
    def resolve_status(obj: Tenancy) -> str:
        return obj.current_status(timezone.localdate())

    @staticmethod
    def resolve_access_revoked(obj: Tenancy, context: dict[str, Any]) -> bool | None:
        return obj.access_revoked if _is_owner(obj, context) else None

    @staticmethod
    def resolve_access_revoked_at(obj: Tenancy, context: dict[str, Any]) -> datetime | None:
        return obj.access_revoked_at if _is_owner(obj, context) else None


class ReplaceOut(Schema):
    archived: TenancyOut
    created: TenancyOut


class TransferCodeIn(Schema):
    email: Email


class TransferIn(Schema):
    """The next owner by e-mail and name (K5 of stage 7, D6 of stage 13); an existing account
    keeps its data. ``code``: from the owner's mailbox, for this address (``transfer-code/``)."""

    email: Email
    code: MailCode
    display_name: DisplayName
    last_name: LastName | None = None
    phone: PersonPhone | None = None
    preferred_language: Language = Language.PL


class RespondIn(Schema):
    accept: bool


class TransferOut(Schema):
    """``to_name``: for the sender the address he typed in, until the person accepts."""

    id: int
    apartment_id: int
    apartment_name: str
    from_user_id: int
    from_name: str
    to_user_id: int
    to_name: str
    status: str
    created_at: datetime
    responded_at: datetime | None

    @staticmethod
    def resolve_apartment_name(obj: OwnershipTransfer) -> str:
        return obj.apartment.name

    @staticmethod
    def resolve_from_name(obj: OwnershipTransfer, context: dict[str, Any]) -> str:
        return person_name(obj.from_user, viewer_language(context))

    @staticmethod
    def resolve_to_name(obj: OwnershipTransfer, context: dict[str, Any]) -> str:
        accepted = obj.status == OwnershipTransfer.Status.ACCEPTED
        if not accepted and context["request"].user.pk != obj.to_user_id:
            return obj.to_user.email
        return person_name(obj.to_user, viewer_language(context))
