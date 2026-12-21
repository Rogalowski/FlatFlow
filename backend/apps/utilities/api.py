"""Utilities, meters, tariffs, billing periods, shares, payments and opt-outs.

Mounted at the API root with full paths: ``/apartments/{id}/utilities/``, ``/tenancies/{id}/
exclusions/``, ``/shares/{id}/``, ``/payments/{id}/``.
"""

from typing import Any

from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from ninja import Router, Status

from apps.accounts.models import Language
from apps.accounts.services import current_user
from apps.apartments.access import get_membership, require_owner
from apps.core.errors import ApiError
from apps.utilities.models import (
    BillingPeriod,
    Meter,
    SharePayment,
    TariffVersion,
    TenancyUtilityExclusion,
    UtilityEntry,
    UtilityParticipantShare,
    UtilityService,
)
from apps.utilities.schemas import (
    CloneIn,
    EntryIn,
    EntryOut,
    EntryPatch,
    ExclusionIn,
    ExclusionOut,
    ExclusionPatch,
    MeterIn,
    MeterOut,
    MeterPatch,
    PaymentIn,
    PaymentOut,
    PeriodIn,
    PeriodOut,
    PeriodPatch,
    PeriodSummaryOut,
    PublishIn,
    SeriesOut,
    ShareOut,
    SharePatch,
    SuggestionOut,
    TariffIn,
    TariffOut,
    TariffPatch,
    UtilityIn,
    UtilityOut,
    UtilityPatch,
)
from apps.utilities.services import bill_pdf, billing, catalog, exclusions
from apps.utilities.services import payment_qr as payment_qr_code

router = Router(tags=["utilities"])
APARTMENT = "/apartments/{apartment_id}"
PERIOD = APARTMENT + "/billing-periods/{period_id}"


# --- Utilities ---------------------------------------------------------------------------------


@router.get(APARTMENT + "/utilities/", response=list[UtilityOut])
def list_utilities(request: HttpRequest, apartment_id: int) -> QuerySet[UtilityService]:
    return get_membership(current_user(request), apartment_id).apartment.utility_services.all()


@router.post(APARTMENT + "/utilities/", response={201: UtilityOut})
def create_utility(
    request: HttpRequest, apartment_id: int, payload: UtilityIn
) -> Status[UtilityService]:
    apartment = require_owner(current_user(request), apartment_id)
    return Status(201, catalog.add_service(apartment, payload))


@router.patch(APARTMENT + "/utilities/{service_id}/", response=UtilityOut)
def update_utility(
    request: HttpRequest, apartment_id: int, service_id: int, payload: UtilityPatch
) -> UtilityService:
    service = catalog.get_service(require_owner(current_user(request), apartment_id), service_id)
    changes = payload.changes()
    for field, value in changes.items():
        setattr(service, field, value)
    service.save(update_fields=list(changes))
    return service


@router.delete(APARTMENT + "/utilities/{service_id}/", response={204: None})
def delete_utility(request: HttpRequest, apartment_id: int, service_id: int) -> Status[None]:
    apartment = require_owner(current_user(request), apartment_id)
    catalog.delete_service(catalog.get_service(apartment, service_id))
    return Status(204, None)


# --- Meters ------------------------------------------------------------------------------------


@router.get(APARTMENT + "/meters/", response=list[MeterOut])
def list_meters(request: HttpRequest, apartment_id: int) -> QuerySet[Meter]:
    apartment = get_membership(current_user(request), apartment_id).apartment
    return Meter.objects.filter(utility_service__apartment=apartment)


@router.post(APARTMENT + "/meters/", response={201: MeterOut})
def create_meter(request: HttpRequest, apartment_id: int, payload: MeterIn) -> Status[Meter]:
    apartment = require_owner(current_user(request), apartment_id)
    return Status(201, catalog.add_meter(apartment, payload))


@router.patch(APARTMENT + "/meters/{meter_id}/", response=MeterOut)
def update_meter(
    request: HttpRequest, apartment_id: int, meter_id: int, payload: MeterPatch
) -> Meter:
    """Meter replacement: deactivate the old one (``replaced_at``), then add the new one."""
    meter = catalog.get_meter(require_owner(current_user(request), apartment_id), meter_id)
    changes = payload.changes()
    for field, value in changes.items():
        setattr(meter, field, value)
    meter.save(update_fields=list(changes))
    return meter


@router.delete(APARTMENT + "/meters/{meter_id}/", response={204: None})
def delete_meter(request: HttpRequest, apartment_id: int, meter_id: int) -> Status[None]:
    apartment = require_owner(current_user(request), apartment_id)
    catalog.delete_meter(catalog.get_meter(apartment, meter_id))
    return Status(204, None)


# --- Tariffs -----------------------------------------------------------------------------------


@router.get(APARTMENT + "/tariffs/", response=list[TariffOut])
def list_tariffs(request: HttpRequest, apartment_id: int) -> QuerySet[TariffVersion]:
    """Every member sees the rates (full transparency)."""
    apartment = get_membership(current_user(request), apartment_id).apartment
    return TariffVersion.objects.filter(utility_service__apartment=apartment).prefetch_related(
        "components"
    )


@router.post(APARTMENT + "/tariffs/", response={201: TariffOut})
def create_tariff(
    request: HttpRequest, apartment_id: int, payload: TariffIn
) -> Status[TariffVersion]:
    apartment = require_owner(current_user(request), apartment_id)
    return Status(201, catalog.add_tariff(apartment, payload))


@router.patch(APARTMENT + "/tariffs/{tariff_id}/", response=TariffOut)
def update_tariff(
    request: HttpRequest, apartment_id: int, tariff_id: int, payload: TariffPatch
) -> TariffVersion:
    tariff = catalog.get_tariff(require_owner(current_user(request), apartment_id), tariff_id)
    changes = payload.changes()
    changes.pop("components", None)
    return catalog.save_tariff(tariff, changes, payload.components)


@router.delete(APARTMENT + "/tariffs/{tariff_id}/", response={204: None})
def delete_tariff(request: HttpRequest, apartment_id: int, tariff_id: int) -> Status[None]:
    apartment = require_owner(current_user(request), apartment_id)
    catalog.delete_tariff(catalog.get_tariff(apartment, tariff_id))
    return Status(204, None)


@router.post(APARTMENT + "/tariffs/{tariff_id}/clone/", response={201: TariffOut})
def clone_tariff(
    request: HttpRequest, apartment_id: int, tariff_id: int, payload: CloneIn
) -> Status[TariffVersion]:
    user = current_user(request)
    source = catalog.get_tariff(require_owner(user, apartment_id), tariff_id)
    return Status(201, catalog.clone_tariff(user, source, payload))


# --- Billing periods ---------------------------------------------------------------------------


def _owner_period(request: HttpRequest, apartment_id: int, period_id: int) -> BillingPeriod:
    return billing.get_period(require_owner(current_user(request), apartment_id), period_id)


@router.get(APARTMENT + "/billing-periods/", response=list[PeriodSummaryOut])
def list_periods(request: HttpRequest, apartment_id: int) -> QuerySet[BillingPeriod]:
    user = current_user(request)
    return billing.visible_periods(get_membership(user, apartment_id), user)


@router.post(APARTMENT + "/billing-periods/", response={201: PeriodOut})
def create_period(
    request: HttpRequest, apartment_id: int, payload: PeriodIn
) -> Status[BillingPeriod]:
    apartment = require_owner(current_user(request), apartment_id)
    return Status(201, billing.create_period(apartment, payload))


@router.get(PERIOD + "/", response=PeriodOut)
def get_period(request: HttpRequest, apartment_id: int, period_id: int) -> BillingPeriod:
    user = current_user(request)
    return billing.get_visible_period(get_membership(user, apartment_id), user, period_id)


@router.patch(PERIOD + "/", response=PeriodOut)
def update_period(
    request: HttpRequest, apartment_id: int, period_id: int, payload: PeriodPatch
) -> BillingPeriod:
    period = _owner_period(request, apartment_id, period_id)
    return billing.update_period(period, payload.changes())


@router.delete(PERIOD + "/", response={204: None})
def delete_period(request: HttpRequest, apartment_id: int, period_id: int) -> Status[None]:
    billing.delete_period(_owner_period(request, apartment_id, period_id))
    return Status(204, None)


@router.get(PERIOD + "/reading-suggestions/", response=list[SuggestionOut])
def reading_suggestions(
    request: HttpRequest, apartment_id: int, period_id: int
) -> list[dict[str, Any]]:
    """Suggested ``value_before`` of the active meters (always editable)."""
    return billing.reading_suggestions(_owner_period(request, apartment_id, period_id))


@router.post(PERIOD + "/recalculate/", response=PeriodOut)
def recalculate(request: HttpRequest, apartment_id: int, period_id: int) -> BillingPeriod:
    return billing.recalculate(_owner_period(request, apartment_id, period_id))


@router.post(PERIOD + "/publish/", response=PeriodOut)
def publish(
    request: HttpRequest, apartment_id: int, period_id: int, payload: PublishIn
) -> BillingPeriod:
    period = _owner_period(request, apartment_id, period_id)
    return billing.publish(period, payload.due_date, notify_tenants=payload.notify)


@router.post(PERIOD + "/reopen/", response=PeriodOut)
def reopen(request: HttpRequest, apartment_id: int, period_id: int) -> BillingPeriod:
    return billing.reopen(_owner_period(request, apartment_id, period_id))


# --- Entries -----------------------------------------------------------------------------------


@router.post(PERIOD + "/entries/", response={201: EntryOut})
def create_entry(
    request: HttpRequest, apartment_id: int, period_id: int, payload: EntryIn
) -> Status[UtilityEntry]:
    """``value_before`` omitted = the last reading; a differing one only warns (``warnings``)."""
    period = _owner_period(request, apartment_id, period_id)
    return Status(201, billing.add_entry(period, payload))


@router.patch(PERIOD + "/entries/{entry_id}/", response=EntryOut)
def update_entry(
    request: HttpRequest, apartment_id: int, period_id: int, entry_id: int, payload: EntryPatch
) -> UtilityEntry:
    entry = billing.get_entry(_owner_period(request, apartment_id, period_id), entry_id)
    changes = payload.changes()
    changes.pop("readings", None)
    readings = payload.readings if "readings" in payload.model_fields_set else None
    return billing.update_entry(entry, changes, readings)


@router.delete(PERIOD + "/entries/{entry_id}/", response={204: None})
def delete_entry(
    request: HttpRequest, apartment_id: int, period_id: int, entry_id: int
) -> Status[None]:
    period = _owner_period(request, apartment_id, period_id)
    billing.delete_entry(billing.get_entry(period, entry_id))
    return Status(204, None)


# --- Shares and payments -----------------------------------------------------------------------


@router.get("/shares/{share_id}/", response=ShareOut)
def get_share(request: HttpRequest, share_id: int) -> UtilityParticipantShare:
    return billing.get_share(current_user(request), share_id, write=False)


@router.get("/shares/{share_id}/payment-qr/", response={200: None})
def payment_qr(request: HttpRequest, share_id: int) -> HttpResponse:
    """SVG of the ZBP bank-transfer QR code for the amount still to pay."""
    share = billing.get_share(current_user(request), share_id, write=False)
    payload = payment_qr_code.share_payload(share)
    return HttpResponse(payment_qr_code.qr_svg(payload), content_type="image/svg+xml")


@router.get("/shares/{share_id}/export-pdf/", response={200: None})
def export_pdf(request: HttpRequest, share_id: int, lang: Language | None = None) -> HttpResponse:
    """The bill as a PDF in ``lang`` (default: the user's language)."""
    user = current_user(request)
    share = billing.get_share(user, share_id, write=False)
    content = bill_pdf.bill(share, lang or user.preferred_language, timezone.localdate())
    response = HttpResponse(bill_pdf.render(content), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{bill_pdf.filename(share)}"'
    return response


@router.get(APARTMENT + "/analytics/utilities/", response=list[SeriesOut])
def analytics(
    request: HttpRequest, apartment_id: int, years: str | None = None
) -> list[dict[str, Any]]:
    """Monthly cost and usage per utility for the charts; ``years`` e.g. ``2025,2026``."""
    apartment = get_membership(current_user(request), apartment_id).apartment
    try:
        wanted = [int(y) for y in years.split(",")] if years else None
    except ValueError as exc:
        raise ApiError(422, "validation_error", "years: comma-separated years") from exc
    return billing.analytics(apartment, wanted)


@router.patch("/shares/{share_id}/", response=ShareOut)
def update_share(
    request: HttpRequest, share_id: int, payload: SharePatch
) -> UtilityParticipantShare:
    share = billing.get_share(current_user(request), share_id, write=True)
    return billing.update_share(share, payload.changes())


@router.post("/shares/{share_id}/payments/", response={201: PaymentOut})
def add_payment(request: HttpRequest, share_id: int, payload: PaymentIn) -> Status[SharePayment]:
    user = current_user(request)
    share = billing.get_share(user, share_id, write=True)
    return Status(201, billing.add_payment(share, payload, user))


@router.delete("/payments/{payment_id}/", response={204: None})
def delete_payment(request: HttpRequest, payment_id: int) -> Status[None]:
    billing.delete_payment(billing.get_payment(current_user(request), payment_id))
    return Status(204, None)


# --- Opt-outs (stage 1) ------------------------------------------------------------------------


@router.get("/tenancies/{tenancy_id}/exclusions/", response=list[ExclusionOut])
def list_exclusions(request: HttpRequest, tenancy_id: int) -> QuerySet[TenancyUtilityExclusion]:
    tenancy = exclusions.get_tenancy(current_user(request), tenancy_id, write=False)
    return tenancy.exclusions.select_related("utility_service")


@router.post("/tenancies/{tenancy_id}/exclusions/", response={201: ExclusionOut})
def create_exclusion(
    request: HttpRequest, tenancy_id: int, payload: ExclusionIn
) -> Status[TenancyUtilityExclusion]:
    tenancy = exclusions.get_tenancy(current_user(request), tenancy_id, write=True)
    return Status(201, exclusions.add_exclusion(tenancy, payload))


@router.patch("/tenancies/{tenancy_id}/exclusions/{exclusion_id}/", response=ExclusionOut)
def update_exclusion(
    request: HttpRequest, tenancy_id: int, exclusion_id: int, payload: ExclusionPatch
) -> TenancyUtilityExclusion:
    tenancy = exclusions.get_tenancy(current_user(request), tenancy_id, write=True)
    exclusion = exclusions.get_exclusion(tenancy, exclusion_id)
    return exclusions.update_exclusion(exclusion, payload.changes())


@router.delete("/tenancies/{tenancy_id}/exclusions/{exclusion_id}/", response={204: None})
def delete_exclusion(request: HttpRequest, tenancy_id: int, exclusion_id: int) -> Status[None]:
    tenancy = exclusions.get_tenancy(current_user(request), tenancy_id, write=True)
    exclusions.get_exclusion(tenancy, exclusion_id).delete()
    return Status(204, None)
