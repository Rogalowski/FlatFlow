from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, ClassVar

from ninja import Schema
from pydantic import Field, StringConstraints

from apps.accounts.naming import person_name, viewer_language
from apps.core.schemas import Money, PatchSchema
from apps.utilities.models import (
    BillingPeriod,
    SharePayment,
    SplitMethod,
    TariffComponent,
    TenancyUtilityExclusion,
    UtilityEntry,
    UtilityParticipantShare,
    UtilityService,
)
from apps.utilities.services import billing


def _text(max_length: int, min_length: int = 0) -> Any:
    return StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)


Reason = Annotated[str, _text(200)]
Name = Annotated[str, _text(80, 1)]
Unit = Annotated[str, _text(16)]
Serial = Annotated[str, _text(64)]
Label = Annotated[str, _text(60)]
Note = Annotated[str, _text(200)]
SortOrder = Annotated[int, Field(ge=0, le=1000)]
Reading = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=3)]
UnitPrice = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=6)]
VatRate = Annotated[Decimal, Field(ge=0, le=1, max_digits=5, decimal_places=4)]
Conversion = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=5)]
SignedMoney = Annotated[Decimal, Field(max_digits=10, decimal_places=2)]
PaymentAmount = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]


# --- Exclusions (stage 1) ----------------------------------------------------------------------


class ExclusionIn(Schema):
    utility_service_id: int
    valid_from: date
    valid_to: date | None = None
    reason: Reason = ""


class ExclusionPatch(PatchSchema):
    NULLABLE: ClassVar[frozenset[str]] = frozenset({"valid_to"})

    valid_from: date | None = None
    valid_to: date | None = None
    reason: Reason | None = None


class ExclusionOut(Schema):
    id: int
    tenancy_id: int
    utility_service_id: int
    utility_service_name: str
    valid_from: date
    valid_to: date | None
    reason: str

    @staticmethod
    def resolve_utility_service_name(obj: TenancyUtilityExclusion) -> str:
        return obj.utility_service.name


# --- Utilities, meters, tariffs ----------------------------------------------------------------


class UtilityIn(Schema):
    """``allow_opt_out`` omitted: on for INTERNET, off otherwise."""

    code: UtilityService.Code
    name: Name
    unit: Unit = ""
    is_metered: bool = False
    allow_opt_out: bool | None = None
    sort_order: SortOrder = 0
    is_active: bool = True


class UtilityPatch(PatchSchema):
    name: Name | None = None
    unit: Unit | None = None
    is_metered: bool | None = None
    allow_opt_out: bool | None = None
    sort_order: SortOrder | None = None
    is_active: bool | None = None


class UtilityOut(Schema):
    id: int
    code: str
    name: str
    unit: str
    is_metered: bool
    allow_opt_out: bool
    sort_order: int
    is_active: bool


class MeterIn(Schema):
    utility_service_id: int
    name: Name
    serial_number: Serial = ""
    is_active: bool = True
    installed_at: date | None = None
    replaced_at: date | None = None


class MeterPatch(PatchSchema):
    NULLABLE: ClassVar[frozenset[str]] = frozenset({"installed_at", "replaced_at"})

    name: Name | None = None
    serial_number: Serial | None = None
    is_active: bool | None = None
    installed_at: date | None = None
    replaced_at: date | None = None


class MeterOut(Schema):
    id: int
    utility_service_id: int
    name: str
    serial_number: str
    is_active: bool
    installed_at: date | None
    replaced_at: date | None


class ComponentIn(Schema):
    name: Name
    component_type: TariffComponent.Kind
    unit_price_net: UnitPrice
    sort_order: SortOrder = 0


class ComponentOut(Schema):
    id: int
    name: str
    component_type: str
    unit_price_net: Decimal
    sort_order: int


# A tariff has a few; the limit is against filling the database (a clone copies them all)
Components = Annotated[list[ComponentIn], Field(min_length=1, max_length=30)]


class TariffIn(Schema):
    utility_service_id: int
    name: Name
    valid_from: date
    valid_to: date | None = None
    vat_rate: VatRate
    conversion_factor: Conversion = Decimal(1)
    split_method: SplitMethod
    is_template: bool = False
    components: Components


class TariffPatch(PatchSchema):
    """``components`` replaces the whole list."""

    NULLABLE: ClassVar[frozenset[str]] = frozenset({"valid_to"})

    name: Name | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    vat_rate: VatRate | None = None
    conversion_factor: Conversion | None = None
    split_method: SplitMethod | None = None
    is_template: bool | None = None
    components: Components | None = None


class TariffOut(Schema):
    id: int
    utility_service_id: int
    name: str
    valid_from: date
    valid_to: date | None
    vat_rate: Decimal
    conversion_factor: Decimal
    split_method: str
    is_template: bool
    components: list[ComponentOut]


class CloneIn(Schema):
    """Copy of a tariff from ``valid_from``; ``utility_service_id`` may be a utility of another
    apartment of the same owner (default: the same utility). A clone is a dated tariff unless
    ``is_template``."""

    valid_from: date
    valid_to: date | None = None
    name: Name | None = None
    utility_service_id: int | None = None
    is_template: bool = False


# --- Billing periods, entries, readings --------------------------------------------------------


class PeriodIn(Schema):
    """Dates omitted: the whole month. ``label`` omitted: MM/YYYY or the date range.
    ``with_entries``: an entry for every active utility with a tariff valid at the start (the
    others are listed in ``missing_utilities``; G7 of stage 6)."""

    year: Annotated[int, Field(ge=2000, le=2100)]
    month: Annotated[int, Field(ge=1, le=12)]
    period_type: BillingPeriod.Type = BillingPeriod.Type.FULL_MONTH
    date_from: date | None = None
    date_to: date | None = None
    reading_date: date | None = None
    include_rent: bool = False
    label: Label = ""
    notes: Annotated[str, _text(2000)] = ""
    with_entries: bool = False


class PeriodPatch(PatchSchema):
    NULLABLE: ClassVar[frozenset[str]] = frozenset({"reading_date"})

    period_type: BillingPeriod.Type | None = None
    date_from: date | None = None
    date_to: date | None = None
    reading_date: date | None = None
    include_rent: bool | None = None
    label: Label | None = None
    notes: Annotated[str, _text(2000)] | None = None


class ReadingIn(Schema):
    """``value_before`` omitted: the meter's last ``value_after`` before the period."""

    meter_id: int
    value_before: Reading | None = None
    value_after: Reading


class EntryIn(Schema):
    """``tariff_version_id`` omitted: the utility's tariff valid at the start of the period."""

    utility_service_id: int
    tariff_version_id: int | None = None
    manual_quantity: Reading | None = None
    override_cost_gross: Money | None = None
    split_method_override: SplitMethod | None = None
    readings: list[ReadingIn] = []


class EntryPatch(PatchSchema):
    """``readings`` replaces the whole list."""

    NULLABLE: ClassVar[frozenset[str]] = frozenset(
        {"manual_quantity", "override_cost_gross", "split_method_override"}
    )

    tariff_version_id: int | None = None
    manual_quantity: Reading | None = None
    override_cost_gross: Money | None = None
    split_method_override: SplitMethod | None = None
    readings: list[ReadingIn] | None = None


class ReadingOut(Schema):
    id: int
    meter_id: int
    meter_name: str
    value_before: Decimal
    value_after: Decimal

    @staticmethod
    def resolve_meter_name(obj: Any) -> str:
        return str(obj.meter.name)


class WarningOut(Schema):
    """Soft warning, never a block. ``reading_gap``: ``value_before`` differs from the meter's
    last reading (``meter_id``, ``expected``, ``actual``). ``tariff_not_valid``: the pinned tariff
    is not valid at the period's start (``tariff_version_id``). ``reading_missing``: a metered
    utility without readings, quantity or a manual cost (G7 of stage 6)."""

    code: str
    meter_id: int | None = None
    expected: Decimal | None = None
    actual: Decimal | None = None
    tariff_version_id: int | None = None


class EntryOut(Schema):
    id: int
    utility_service_id: int
    utility_service_name: str
    unit: str
    tariff_version_id: int
    date_from: date
    date_to: date
    days_count: int
    reading_date: date | None
    manual_quantity: Decimal | None
    calculated_usage: Decimal | None
    calculated_cost_gross: Decimal | None
    override_cost_gross: Decimal | None
    split_method_override: str | None
    readings: list[ReadingOut]
    warnings: list[WarningOut]

    @staticmethod
    def resolve_utility_service_name(obj: UtilityEntry) -> str:
        return obj.utility_service.name

    @staticmethod
    def resolve_unit(obj: UtilityEntry) -> str:
        return obj.utility_service.unit

    @staticmethod
    def resolve_split_method_override(obj: UtilityEntry) -> str | None:
        return obj.split_method_override or None

    @staticmethod
    def resolve_warnings(obj: UtilityEntry) -> list[dict[str, Any]]:
        return billing.entry_warnings(obj)


class SuggestionOut(Schema):
    utility_service_id: int
    meter_id: int
    meter_name: str
    value_before: Decimal | None


class PaymentIn(Schema):
    amount: PaymentAmount
    paid_at: date
    payment_method: SharePayment.Method = SharePayment.Method.TRANSFER
    note: Note = ""


class PaymentOut(Schema):
    id: int
    amount: Decimal
    paid_at: date
    payment_method: str
    note: str
    created_at: datetime


class ShareOut(Schema):
    id: int
    billing_period_id: int
    tenancy_id: int
    user_id: int
    display_name: str
    color_hex: str
    days_present: int
    room_weight_snapshot: Decimal
    effective_weight_snapshot: Decimal
    excluded_services: list[int]
    media_breakdown: dict[str, Decimal]
    media_total: Decimal
    rent_amount: Decimal
    manual_adjustment: Decimal
    grand_total: Decimal
    due_date: date | None
    amount_paid: Decimal
    remaining_amount: Decimal
    payment_status: str
    transfer_title: str
    settled_at: datetime | None
    payments: list[PaymentOut]

    @staticmethod
    def resolve_user_id(obj: UtilityParticipantShare) -> int:
        return obj.tenancy.user_id

    @staticmethod
    def resolve_display_name(obj: UtilityParticipantShare, context: dict[str, Any]) -> str:
        return person_name(obj.tenancy.user, viewer_language(context))

    @staticmethod
    def resolve_color_hex(obj: UtilityParticipantShare) -> str:
        return obj.tenancy.user.color_hex

    @staticmethod
    def resolve_excluded_services(obj: UtilityParticipantShare) -> list[int]:
        return list(obj.excluded_services_json)

    @staticmethod
    def resolve_media_breakdown(obj: UtilityParticipantShare) -> dict[str, Any]:
        return dict(obj.media_breakdown_json)


def _rents(obj: UtilityParticipantShare) -> bool:
    return obj.billing_period.apartment.residents_see_rents


class OtherShareOut(Schema):
    """Another person's share as a participant sees it (R2 of stage 8): the utilities always,
    the rent, totals and payment state only when the owner shares rents (else ``null``); never
    the share id, the payments, the transfer title or the due date (only the own bill has them)."""

    tenancy_id: int
    user_id: int
    display_name: str
    color_hex: str
    days_present: int
    room_weight_snapshot: Decimal
    effective_weight_snapshot: Decimal
    excluded_services: list[int]
    media_breakdown: dict[str, Decimal]
    media_total: Decimal
    rent_amount: Decimal | None
    manual_adjustment: Decimal | None
    grand_total: Decimal | None
    amount_paid: Decimal | None
    remaining_amount: Decimal | None
    payment_status: str | None

    @staticmethod
    def resolve_user_id(obj: UtilityParticipantShare) -> int:
        return ShareOut.resolve_user_id(obj)

    @staticmethod
    def resolve_display_name(obj: UtilityParticipantShare, context: dict[str, Any]) -> str:
        return ShareOut.resolve_display_name(obj, context)

    @staticmethod
    def resolve_color_hex(obj: UtilityParticipantShare) -> str:
        return ShareOut.resolve_color_hex(obj)

    @staticmethod
    def resolve_excluded_services(obj: UtilityParticipantShare) -> list[int]:
        return ShareOut.resolve_excluded_services(obj)

    @staticmethod
    def resolve_media_breakdown(obj: UtilityParticipantShare) -> dict[str, Any]:
        return ShareOut.resolve_media_breakdown(obj)

    @staticmethod
    def resolve_rent_amount(obj: UtilityParticipantShare) -> Decimal | None:
        return obj.rent_amount if _rents(obj) else None

    @staticmethod
    def resolve_manual_adjustment(obj: UtilityParticipantShare) -> Decimal | None:
        return obj.manual_adjustment if _rents(obj) else None

    @staticmethod
    def resolve_grand_total(obj: UtilityParticipantShare) -> Decimal | None:
        return obj.grand_total if _rents(obj) else None

    @staticmethod
    def resolve_amount_paid(obj: UtilityParticipantShare) -> Decimal | None:
        return obj.amount_paid if _rents(obj) else None

    @staticmethod
    def resolve_remaining_amount(obj: UtilityParticipantShare) -> Decimal | None:
        return obj.remaining_amount if _rents(obj) else None

    @staticmethod
    def resolve_payment_status(obj: UtilityParticipantShare) -> str | None:
        return obj.payment_status if _rents(obj) else None


class SharePatch(PatchSchema):
    NULLABLE: ClassVar[frozenset[str]] = frozenset({"due_date"})

    manual_adjustment: SignedMoney | None = None
    due_date: date | None = None
    transfer_title: Annotated[str, _text(140)] | None = None


class PublishIn(Schema):
    """``due_date`` omitted: kept from an earlier publication, else publication + due days.
    ``notify``: tell the tenants (a correction when published before)."""

    due_date: date | None = None
    notify: bool = True


class PointOut(Schema):
    year: int
    month: int
    usage: Decimal
    cost: Decimal


class SeriesOut(Schema):
    """One utility's monthly cost and physical usage (in ``unit``)."""

    utility_service_id: int
    code: str
    name: str
    unit: str
    points: list[PointOut]


class PeriodSummaryOut(Schema):
    id: int
    year: int
    month: int
    period_type: str
    date_from: date
    date_to: date
    days_in_month: int
    reading_date: date | None
    include_rent: bool
    published_at: datetime | None
    due_date: date | None
    label: str
    status: str
    notes: str
    total_gross: Decimal

    @staticmethod
    def resolve_total_gross(obj: BillingPeriod) -> Decimal:
        return billing.period_total(obj)


class PeriodOut(PeriodSummaryOut):
    """A period with its entries; ``shares`` are all of them for the owner and the managers, the
    own one for a participant, who also gets the others in ``other_shares`` when the owner shares
    them. ``missing_utilities``: active utilities without an entry (drafts only)."""

    entries: list[EntryOut]
    shares: list[ShareOut]
    other_shares: list[OtherShareOut]
    missing_utilities: list[str]

    @staticmethod
    def resolve_entries(obj: BillingPeriod) -> list[UtilityEntry]:
        return list(
            obj.entries.select_related("utility_service").prefetch_related("readings__meter")
        )

    @staticmethod
    def resolve_shares(obj: BillingPeriod, context: dict[str, Any]) -> list[Any]:
        return list(billing.visible_shares(obj, context["request"].user))

    @staticmethod
    def resolve_other_shares(obj: BillingPeriod, context: dict[str, Any]) -> list[Any]:
        return billing.other_shares(obj, context["request"].user)

    @staticmethod
    def resolve_missing_utilities(obj: BillingPeriod) -> list[str]:
        return billing.missing_utilities(obj)
