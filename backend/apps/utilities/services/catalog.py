"""Utilities, meters and tariffs of an apartment, including tariff versioning and cloning."""

from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from django.db import transaction
from django.db.models import Q

from apps.accounts.models import User
from apps.apartments.access import managed_ids
from apps.apartments.models import Apartment, ApartmentModule
from apps.core.errors import ApiError
from apps.utilities.models import (
    BillingPeriod,
    Meter,
    TariffComponent,
    TariffVersion,
    UtilityEntry,
    UtilityService,
)

if TYPE_CHECKING:
    from apps.utilities.schemas import CloneIn, ComponentIn, MeterIn, TariffIn, UtilityIn


def _not_found(what: str) -> ApiError:
    return ApiError(404, "not_found", f"{what} not found")


# --- Utilities ---------------------------------------------------------------------------------


def get_service(apartment: Apartment, service_id: int) -> UtilityService:
    service = apartment.utility_services.filter(pk=service_id).first()
    if service is None:
        raise _not_found("Utility")
    return service


def add_service(apartment: Apartment, data: UtilityIn) -> UtilityService:
    fields = data.model_dump()
    if fields["allow_opt_out"] is None:
        fields["allow_opt_out"] = data.code == UtilityService.Code.INTERNET
    return UtilityService.objects.create(apartment=apartment, **fields)


def delete_service(service: UtilityService) -> None:
    """Only an unused utility can go; one with entries or opt-outs is deactivated instead."""
    if service.entries.exists() or service.exclusions.exists():
        raise ApiError(409, "utility_in_use", "The utility is used; deactivate it instead")
    service.delete()


# --- Meters ------------------------------------------------------------------------------------


def get_meter(apartment: Apartment, meter_id: int) -> Meter:
    meter = Meter.objects.filter(pk=meter_id, utility_service__apartment=apartment).first()
    if meter is None:
        raise _not_found("Meter")
    return meter


def add_meter(apartment: Apartment, data: MeterIn) -> Meter:
    service = get_service(apartment, data.utility_service_id)
    return Meter.objects.create(
        **data.model_dump(exclude={"utility_service_id"}), utility_service=service
    )


def delete_meter(meter: Meter) -> None:
    if meter.readings.exists():
        raise ApiError(409, "meter_in_use", "The meter has readings; deactivate it instead")
    meter.delete()


# --- Tariffs -----------------------------------------------------------------------------------


def get_tariff(apartment: Apartment, tariff_id: int) -> TariffVersion:
    tariff = (
        TariffVersion.objects.filter(pk=tariff_id, utility_service__apartment=apartment)
        .prefetch_related("components")
        .first()
    )
    if tariff is None:
        raise _not_found("Tariff")
    return tariff


def _in_published_period(tariff: TariffVersion) -> bool:
    return tariff.entries.exclude(billing_period__status=BillingPeriod.Status.DRAFT).exists()


def save_tariff(
    tariff: TariffVersion,
    changes: dict[str, Any] | None = None,
    components: list[ComponentIn] | list[TariffComponent] | None = None,
) -> TariffVersion:
    """Validate and save a tariff (and replace its components when given).

    A tariff of a published period is frozen except for its name and end date: clone it to
    change prices. A new dated tariff closes the open-ended one it follows; dated tariffs of a
    utility may not overlap.
    """
    touches_prices = components is not None or bool(set(changes or {}) - {"name", "valid_to"})
    if tariff.pk and touches_prices and _in_published_period(tariff):
        raise ApiError(409, "tariff_in_use", "The tariff is used in a published period; clone it")
    is_new = tariff.pk is None
    for field, value in (changes or {}).items():
        setattr(tariff, field, value)
    if tariff.valid_to is not None and tariff.valid_to < tariff.valid_from:
        raise ApiError(400, "invalid_dates", "valid_to is before valid_from")
    with transaction.atomic():
        if not tariff.is_template:
            others = TariffVersion.objects.filter(
                utility_service_id=tariff.utility_service_id, is_template=False
            ).exclude(pk=tariff.pk)
            others.filter(valid_to__isnull=True, valid_from__lt=tariff.valid_from).update(
                valid_to=tariff.valid_from - timedelta(days=1)
            )
            overlapping = others.filter(
                Q(valid_to__isnull=True) | Q(valid_to__gte=tariff.valid_from)
            )
            if tariff.valid_to is not None:
                overlapping = overlapping.filter(valid_from__lte=tariff.valid_to)
            if overlapping.exists():
                raise ApiError(409, "tariff_overlap", "Another tariff is valid in these dates")
        tariff.save()
        if components is not None:
            tariff.components.all().delete()
            TariffComponent.objects.bulk_create(
                TariffComponent(
                    tariff_version=tariff,
                    name=c.name,
                    component_type=c.component_type,
                    unit_price_net=c.unit_price_net,
                    sort_order=c.sort_order,
                )
                for c in components
            )
        if not tariff.is_template and (is_new or {"valid_from", "valid_to"} & set(changes or {})):
            _repin_drafts(tariff)
    return get_tariff(tariff.utility_service.apartment, tariff.pk)


def _covers(tariff: TariffVersion, day: date) -> bool:
    return tariff.valid_from <= day and (tariff.valid_to is None or day <= tariff.valid_to)


def _repin_drafts(tariff: TariffVersion) -> None:
    """A new (or re-dated) version takes over the draft entries of its utility whose dated
    tariff no longer covers their start and it does (G6 of stage 6: no ``tariff_not_valid``
    left behind). Only never-published drafts: a reopened period is a correction and keeps its
    rates; entries on a template stay. The old computed cost is cleared until recalculated."""
    entries = (
        UtilityEntry.objects.filter(
            utility_service_id=tariff.utility_service_id,
            billing_period__status=BillingPeriod.Status.DRAFT,
            billing_period__published_at__isnull=True,
            tariff_version__is_template=False,
            date_from__gte=tariff.valid_from,
        )
        .exclude(tariff_version=tariff)
        .select_related("tariff_version")
    )
    if tariff.valid_to is not None:
        entries = entries.filter(date_from__lte=tariff.valid_to)
    for entry in entries:
        if not _covers(entry.tariff_version, entry.date_from):
            entry.tariff_version = tariff
            entry.calculated_usage = entry.calculated_cost_gross = None
            entry.save(
                update_fields=["tariff_version", "calculated_usage", "calculated_cost_gross"]
            )


def add_tariff(apartment: Apartment, data: TariffIn) -> TariffVersion:
    service = get_service(apartment, data.utility_service_id)
    tariff = TariffVersion(
        utility_service=service, **data.model_dump(exclude={"utility_service_id", "components"})
    )
    return save_tariff(tariff, components=data.components)


def delete_tariff(tariff: TariffVersion) -> None:
    if tariff.entries.exists():
        raise ApiError(409, "tariff_in_use", "The tariff is used by billing periods")
    tariff.delete()


def clone_tariff(user: User, source: TariffVersion, data: CloneIn) -> TariffVersion:
    """Copy a tariff with its components to new dates, optionally to a utility of another
    apartment owned by the same user."""
    target = source.utility_service
    if data.utility_service_id is not None:
        found = UtilityService.objects.filter(
            pk=data.utility_service_id, apartment__in=managed_ids(user, ApartmentModule.BILLING)
        ).first()
        if found is None:
            raise _not_found("Utility")
        target = found
    clone = TariffVersion(
        utility_service=target,
        name=data.name or source.name,
        valid_from=data.valid_from,
        valid_to=data.valid_to,
        vat_rate=source.vat_rate,
        conversion_factor=source.conversion_factor,
        split_method=source.split_method,
        is_template=data.is_template,
    )
    return save_tariff(clone, components=list(source.components.all()))
