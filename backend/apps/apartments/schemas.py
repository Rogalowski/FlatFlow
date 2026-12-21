import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, ClassVar

from django.utils import timezone
from ninja import Schema
from pydantic import AfterValidator, Field, StringConstraints

from apps.accounts.models import Language
from apps.accounts.schemas import DisplayName, Email
from apps.apartments.models import Apartment, Tenancy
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


class ApartmentIn(Schema):
    name: ApartmentName
    address: Address = ""
    billing_day: BillingDay = 2
    default_payment_due_days: DueDays = 7
    rent_proration_mode: Apartment.RentProration = Apartment.RentProration.BY_MONTH_DAYS
    theme_preset: Apartment.Theme = Apartment.Theme.MODERN_TOWER
    bank_account_iban: Iban = ""
    bank_recipient_name: RecipientName = ""
    blik_phone: Phone = ""
    transfer_title_template: TitleTemplate = ""


class ApartmentPatch(PatchSchema):
    name: ApartmentName | None = None
    address: Address | None = None
    billing_day: BillingDay | None = None
    default_payment_due_days: DueDays | None = None
    rent_proration_mode: Apartment.RentProration | None = None
    theme_preset: Apartment.Theme | None = None
    bank_account_iban: Iban | None = None
    bank_recipient_name: RecipientName | None = None
    blik_phone: Phone | None = None
    transfer_title_template: TitleTemplate | None = None


class ApartmentOut(Schema):
    id: int
    name: str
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
    owner_name: str
    is_owner: bool
    created_at: datetime

    @staticmethod
    def resolve_cover_image_url(obj: Apartment) -> str | None:
        return obj.cover_image.url if obj.cover_image else None

    @staticmethod
    def resolve_owner_name(obj: Apartment) -> str:
        return obj.owner.display_name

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


class TenancyCreateIn(Schema):
    """New stay; ``monthly_rent`` omitted = the room's base rent, ``null`` = no rent."""

    room_id: int
    email: Email
    display_name: DisplayName
    preferred_language: Language = Language.PL
    start_date: date
    end_date: date | None = None
    monthly_rent: Money | None = None
    send_invite: bool = True


class TenancyPatch(PatchSchema):
    NULLABLE: ClassVar[frozenset[str]] = frozenset({"end_date", "monthly_rent"})

    start_date: date | None = None
    end_date: date | None = None
    monthly_rent: Money | None = None


class ArchiveIn(Schema):
    end_date: date


class ReplaceIn(Schema):
    """Handover: the current stay ends on ``end_date``, the new person moves into the same room
    on ``start_date`` (default: the next day). ``monthly_rent`` as in ``TenancyCreateIn``."""

    end_date: date
    email: Email
    display_name: DisplayName
    preferred_language: Language = Language.PL
    start_date: date | None = None
    monthly_rent: Money | None = None
    send_invite: bool = True


class RevokeIn(Schema):
    revoked: bool = True


def _sees_private(obj: Tenancy, context: dict[str, Any]) -> bool:
    return context["request"].user.pk in (obj.apartment.owner_id, obj.user_id)


def _is_owner(obj: Tenancy, context: dict[str, Any]) -> bool:
    return bool(context["request"].user.pk == obj.apartment.owner_id)


class TenancyOut(Schema):
    """A stay. For a co-tenant the private fields are ``null``: e-mail and rent are visible to the
    owner and to the person themselves, the access flags only to the owner."""

    id: int
    room_id: int
    room_name: str
    user_id: int
    display_name: str
    color_hex: str
    email: str | None
    role: str
    start_date: date
    end_date: date | None
    monthly_rent: Decimal | None
    status: str
    access_revoked: bool | None
    access_revoked_at: datetime | None

    @staticmethod
    def resolve_room_name(obj: Tenancy) -> str:
        return obj.room.name

    @staticmethod
    def resolve_display_name(obj: Tenancy) -> str:
        return obj.user.display_name

    @staticmethod
    def resolve_color_hex(obj: Tenancy) -> str:
        return obj.user.color_hex

    @staticmethod
    def resolve_email(obj: Tenancy, context: dict[str, Any]) -> str | None:
        return obj.user.email if _sees_private(obj, context) else None

    @staticmethod
    def resolve_monthly_rent(obj: Tenancy, context: dict[str, Any]) -> Decimal | None:
        return obj.monthly_rent if _sees_private(obj, context) else None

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
