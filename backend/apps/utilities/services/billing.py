"""Billing periods: entries and readings, recalculation, publication, shares and payments."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
from typing import TYPE_CHECKING, Any

from django.conf import settings
from django.db import transaction
from django.db.models import DecimalField, OuterRef, Q, QuerySet, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.access import Membership, can_manage, get_membership
from apps.apartments.models import Apartment, ApartmentKind, ApartmentModule, Tenancy
from apps.core.errors import ApiError
from apps.notifications.models import Notification
from apps.notifications.services import REMINDER_HOUR, Reminders, last_notified, notify
from apps.utilities.models import (
    BillingPeriod,
    Meter,
    MeterReading,
    SharePayment,
    TariffVersion,
    UtilityEntry,
    UtilityParticipantShare,
    UtilityService,
)
from apps.utilities.services import calculator
from apps.utilities.services.catalog import get_service

if TYPE_CHECKING:
    from apps.utilities.schemas import EntryIn, PaymentIn, PeriodIn, ReadingIn

ZERO = Decimal("0.00")
Event = Notification.Event
MONEY = DecimalField(max_digits=12, decimal_places=2)
PUBLISHED_STATES = (BillingPeriod.Status.PUBLISHED, BillingPeriod.Status.CLOSED)
Share = UtilityParticipantShare


# --- Periods -----------------------------------------------------------------------------------


def _label(period: BillingPeriod) -> str:
    if period.period_type == BillingPeriod.Type.FULL_MONTH:
        return f"{period.month:02d}/{period.year}"
    return f"{period.date_from:%d.%m}-{period.date_to:%d.%m.%Y}"


def _check_dates(period: BillingPeriod) -> None:
    first, last, _ = calculator.month_bounds(period.year, period.month)
    if not first <= period.date_from <= period.date_to <= last:
        raise ApiError(400, "invalid_dates", "The dates must lie within the month, from <= to")


def create_period(apartment: Apartment, data: PeriodIn) -> BillingPeriod:
    first, last, days = calculator.month_bounds(data.year, data.month)
    period = BillingPeriod(
        apartment=apartment,
        year=data.year,
        month=data.month,
        period_type=data.period_type,
        date_from=data.date_from or first,
        date_to=data.date_to or last,
        days_in_month=days,
        reading_date=data.reading_date,
        include_rent=data.include_rent and not apartment.is_family,
        label=data.label,
        notes=data.notes,
    )
    _check_dates(period)
    period.label = period.label or _label(period)
    with transaction.atomic():
        period.save()
        if data.with_entries:
            _add_all_entries(period)
    return period


def _add_all_entries(period: BillingPeriod) -> None:
    """An entry per active utility with a dated tariff valid at the start (G7 of stage 6); the
    owner then types the readings. Utilities without one stay out (``missing_utilities``)."""
    services = period.apartment.utility_services.filter(is_active=True).order_by("sort_order", "id")
    for service in services:
        try:
            tariff = _pick_tariff(service, period.date_from, None)
        except ApiError:
            continue
        entry = UtilityEntry(billing_period=period, utility_service=service, tariff_version=tariff)
        _sync_dates(entry, period)
        entry.save()


def missing_utilities(period: BillingPeriod) -> list[str]:
    """Names of the active utilities without an entry in a draft (nothing for published)."""
    if period.status != BillingPeriod.Status.DRAFT:
        return []
    return list(
        period.apartment.utility_services.filter(is_active=True)
        .exclude(entries__billing_period=period)
        .order_by("sort_order", "id")
        .values_list("name", flat=True)
    )


def require_draft(period: BillingPeriod) -> None:
    if period.status != BillingPeriod.Status.DRAFT:
        raise ApiError(409, "period_not_draft", "Reopen the period to change it")


def update_period(period: BillingPeriod, changes: dict[str, Any]) -> BillingPeriod:
    require_draft(period)
    automatic_label = period.label == _label(period)
    for field, value in changes.items():
        setattr(period, field, value)
    period.include_rent = period.include_rent and not period.apartment.is_family
    _check_dates(period)
    if automatic_label and "label" not in changes:
        period.label = _label(period)
    with transaction.atomic():
        period.save()
        period.entries.update(
            date_from=period.date_from,
            date_to=period.date_to,
            days_count=(period.date_to - period.date_from).days + 1,
            reading_date=period.reading_date,
        )
    return period


def delete_period(period: BillingPeriod) -> None:
    require_draft(period)
    if SharePayment.objects.filter(share__billing_period=period).exists():
        raise ApiError(409, "share_has_payments", "The period has payments")
    period.delete()


def get_period(apartment: Apartment, period_id: int) -> BillingPeriod:
    period = apartment.billing_periods.select_related("apartment").filter(pk=period_id).first()
    if period is None:
        raise ApiError(404, "not_found", "Billing period not found")
    return period


def visible_periods(membership: Membership, user: User) -> QuerySet[BillingPeriod]:
    """All periods for the owner and the managers. A participant sees the published ones with a
    share of his own; in a family, which has no shares, all of them.

    Annotated with ``billed_total`` (one query for the list instead of one per period).
    """
    billed = (
        UtilityEntry.objects.filter(billing_period=OuterRef("pk"))
        .values("billing_period")
        .annotate(total=Sum(Coalesce("override_cost_gross", "calculated_cost_gross", Value(ZERO))))
        .values("total")
    )
    periods = membership.apartment.billing_periods.select_related("apartment").annotate(
        billed_total=Coalesce(Subquery(billed, output_field=MONEY), Value(ZERO), output_field=MONEY)
    )
    if membership.can_manage(ApartmentModule.BILLING):
        return periods
    published = periods.filter(status__in=PUBLISHED_STATES)
    if membership.apartment.is_family:
        return published
    return published.filter(shares__tenancy__user=user).distinct()


def get_visible_period(membership: Membership, user: User, period_id: int) -> BillingPeriod:
    period = visible_periods(membership, user).filter(pk=period_id).first()
    if period is None:
        raise ApiError(404, "not_found", "Billing period not found")
    return period


def visible_shares(period: BillingPeriod, user: User) -> QuerySet[Share]:
    """Every share for the owner and the managers, only the own one for a participant (rents are
    private); none in a family (it may have old ones, from before the change of the kind)."""
    if period.apartment.is_family:
        return period.shares.none()
    shares = period.shares.select_related("tenancy__user").prefetch_related("payments")
    if can_manage(user, period.apartment, ApartmentModule.BILLING):
        return shares
    return shares.filter(tenancy__user=user)


def other_shares(period: BillingPeriod, user: User) -> list[Share]:
    """The others' shares a participant may see (``Apartment.residents_see``, R1 of stage 8);
    nothing for the owner and the managers, who have them all in ``visible_shares``."""
    apartment = period.apartment
    if apartment.is_family or apartment.residents_see == Apartment.ResidentsSee.NONE:
        return []
    if can_manage(user, apartment, ApartmentModule.BILLING):
        return []
    shares = period.shares.select_related("tenancy__user").exclude(tenancy__user=user)
    for share in shares:
        share.billing_period = period  # the schema reads the apartment's choice from here
    return list(shares)


def period_total(period: BillingPeriod) -> Decimal:
    """Gross utilities of the period as billed (overrides included)."""
    annotated: Decimal | None = getattr(period, "billed_total", None)
    if annotated is not None:
        return annotated.quantize(ZERO)
    total = ZERO
    for override, calculated in period.entries.values_list(
        "override_cost_gross", "calculated_cost_gross"
    ):
        total += override if override is not None else calculated or ZERO
    return total


# --- Entries and readings ----------------------------------------------------------------------


def previous_value(meter: Meter, before: date) -> Decimal | None:
    """The meter's last ``value_after`` in a period that ended before ``before``."""
    reading = (
        MeterReading.objects.filter(meter=meter, utility_entry__date_to__lt=before)
        .order_by("-utility_entry__date_to", "-id")
        .first()
    )
    return reading.value_after if reading else None


def entry_warnings(entry: UtilityEntry) -> list[dict[str, Any]]:
    """Soft warnings, never a block: ``reading_gap`` (value_before differs from the meter's last
    reading) and ``tariff_not_valid`` (the pinned tariff is not valid at the period's start)."""
    warnings: list[dict[str, Any]] = []
    for reading in entry.readings.all():
        expected = previous_value(reading.meter, entry.date_from)
        if expected is not None and expected != reading.value_before:
            warnings.append(
                {
                    "code": "reading_gap",
                    "meter_id": reading.meter_id,
                    "expected": expected,
                    "actual": reading.value_before,
                }
            )
    tariff = entry.tariff_version
    on = entry.date_from
    if not tariff.is_template and not (
        tariff.valid_from <= on and (tariff.valid_to is None or on <= tariff.valid_to)
    ):
        warnings.append({"code": "tariff_not_valid", "tariff_version_id": tariff.pk})
    if (
        entry.utility_service.is_metered
        and entry.manual_quantity is None
        and entry.override_cost_gross is None
        and not entry.readings.all()
    ):
        warnings.append({"code": "reading_missing"})
    return warnings


def reading_suggestions(period: BillingPeriod) -> list[dict[str, Any]]:
    """Suggested ``value_before`` of every active meter of the active metered utilities."""
    meters = Meter.objects.filter(
        utility_service__apartment_id=period.apartment_id,
        utility_service__is_active=True,
        utility_service__is_metered=True,
        is_active=True,
    ).order_by("utility_service__sort_order", "id")
    return [
        {
            "utility_service_id": m.utility_service_id,
            "meter_id": m.pk,
            "meter_name": m.name,
            "value_before": previous_value(m, period.date_from),
        }
        for m in meters
    ]


def _pick_tariff(service: UtilityService, on: date, tariff_id: int | None) -> TariffVersion:
    tariffs = service.tariffs.all()
    if tariff_id is not None:
        tariff = tariffs.filter(pk=tariff_id).first()
    else:
        tariff = (
            tariffs.filter(is_template=False, valid_from__lte=on)
            .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=on))
            .order_by("-valid_from")
            .first()
        )
    if tariff is None:
        raise ApiError(400, "tariff_missing", f"No tariff of {service.name} valid on {on}")
    return tariff


def _save_readings(entry: UtilityEntry, readings: list[ReadingIn]) -> None:
    entry.readings.all().delete()
    seen: set[int] = set()
    for data in readings:
        meter = entry.utility_service.meters.filter(pk=data.meter_id).first()
        if meter is None:
            raise ApiError(400, "meter_not_of_service", "The meter belongs to another utility")
        if meter.pk in seen:
            raise ApiError(400, "invalid_reading", "A meter is read twice")
        seen.add(meter.pk)
        before = data.value_before
        if before is None:
            before = previous_value(meter, entry.date_from)
        if before is None:
            raise ApiError(400, "invalid_reading", f"{meter.name}: value_before is needed")
        if data.value_after < before:
            raise ApiError(400, "invalid_reading", f"{meter.name}: value_after < value_before")
        MeterReading.objects.create(
            utility_entry=entry, meter=meter, value_before=before, value_after=data.value_after
        )


def _sync_dates(entry: UtilityEntry, period: BillingPeriod) -> None:
    entry.date_from, entry.date_to = period.date_from, period.date_to
    entry.days_count = (period.date_to - period.date_from).days + 1
    entry.reading_date = period.reading_date


def add_entry(period: BillingPeriod, data: EntryIn) -> UtilityEntry:
    require_draft(period)
    service = get_service(period.apartment, data.utility_service_id)
    if period.entries.filter(utility_service=service).exists():
        raise ApiError(409, "entry_exists", "The utility is already in this period")
    entry = UtilityEntry(
        billing_period=period,
        utility_service=service,
        tariff_version=_pick_tariff(service, period.date_from, data.tariff_version_id),
        manual_quantity=data.manual_quantity,
        override_cost_gross=data.override_cost_gross,
        split_method_override=data.split_method_override or "",
    )
    _sync_dates(entry, period)
    with transaction.atomic():
        entry.save()
        _save_readings(entry, data.readings)
    return entry


def get_entry(period: BillingPeriod, entry_id: int) -> UtilityEntry:
    entry = period.entries.select_related("utility_service").filter(pk=entry_id).first()
    if entry is None:
        raise ApiError(404, "not_found", "Entry not found")
    return entry


def update_entry(
    entry: UtilityEntry, changes: dict[str, Any], readings: list[ReadingIn] | None = None
) -> UtilityEntry:
    """Apply a PATCH; ``readings`` (when given) replaces all readings of the entry."""
    period = entry.billing_period
    require_draft(period)
    if "tariff_version_id" in changes:
        entry.tariff_version = _pick_tariff(
            entry.utility_service, period.date_from, changes.pop("tariff_version_id")
        )
    if "split_method_override" in changes:
        entry.split_method_override = changes.pop("split_method_override") or ""
    for field, value in changes.items():
        setattr(entry, field, value)
    with transaction.atomic():
        entry.save()
        if readings is not None:
            _save_readings(entry, readings)
    return entry


def delete_entry(entry: UtilityEntry) -> None:
    require_draft(entry.billing_period)
    entry.delete()


# --- Recalculation and publication -------------------------------------------------------------


def _stays(period: BillingPeriod) -> list[Tenancy]:
    return list(
        period.apartment.tenancies.filter(start_date__lte=period.date_to)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=period.date_from))
        .select_related("room", "user")
        .prefetch_related("exclusions")
    )


def _calc_stay(tenancy: Tenancy) -> calculator.Stay:
    exclusions: dict[int, list[tuple[date, date | None]]] = {}
    for e in tenancy.exclusions.all():
        exclusions.setdefault(e.utility_service_id, []).append((e.valid_from, e.valid_to))
    return calculator.Stay(
        tenancy_id=tenancy.pk,
        room_id=tenancy.room_id,
        room_weight=tenancy.room.cost_weight,
        start=tenancy.start_date,
        end=tenancy.end_date,
        monthly_rent=tenancy.monthly_rent,
        exclusions=exclusions,
    )


def _charge(entry: UtilityEntry) -> calculator.Charge:
    tariff = entry.tariff_version
    usage = entry.manual_quantity
    if usage is None:
        usage = sum((r.value_after - r.value_before for r in entry.readings.all()), Decimal(0))
    return calculator.Charge(
        service_id=entry.utility_service_id,
        split_method=entry.split_method_override or tariff.split_method,
        vat_rate=tariff.vat_rate,
        conversion_factor=tariff.conversion_factor,
        components=tuple(
            calculator.Component(c.component_type, c.unit_price_net)
            for c in tariff.components.all()
        ),
        usage=usage,
        override_gross=entry.override_cost_gross,
    )


def _transfer_title(period: BillingPeriod, name: str) -> str:
    template = period.apartment.transfer_title_template or "Media {label} - {name}"
    return template.replace("{label}", period.label).replace("{name}", name)[:140]


def _payment_state(share: Share, paid: Decimal) -> None:
    share.amount_paid = paid
    share.remaining_amount = max(ZERO, share.grand_total - paid)
    if paid >= share.grand_total:
        status = Share.PaymentStatus.PAID
    elif paid > 0:
        status = Share.PaymentStatus.PARTIAL
    else:
        status = Share.PaymentStatus.UNPAID
    if status != Share.PaymentStatus.PAID:
        share.settled_at = None
    elif share.payment_status != status or share.settled_at is None:
        share.settled_at = timezone.now()
    share.payment_status = status


def _check_total(share: Share) -> None:
    if share.grand_total < 0:
        raise ApiError(400, "negative_total", "The manual adjustment exceeds the share")


def _paid(share: Share) -> Decimal:
    if share.pk is None:
        return ZERO
    return share.payments.aggregate(total=Sum("amount"))["total"] or ZERO


def recalculate(period: BillingPeriod, reset_due_dates: bool = False) -> BillingPeriod:
    """Compute the entries and rebuild the shares from the current tenancies, rooms and opt-outs.

    Manual adjustments, payments, transfer titles and per-share due dates stay (a new share gets
    the period's due date; ``reset_due_dates`` gives it to all). A family has costs only: no new
    shares, and of the old ones (from before the change of the kind) those with payments stay.
    """
    require_draft(period)
    entries = list(
        period.entries.select_related("tariff_version").prefetch_related(
            "tariff_version__components", "readings"
        )
    )
    tenancies = {t.pk: t for t in _stays(period)}
    charges = [_charge(e) for e in entries]
    calc_period = calculator.Period(
        date_from=period.date_from,
        date_to=period.date_to,
        days_in_month=period.days_in_month,
        include_rent=period.include_rent,
        rent_mode=period.apartment.rent_proration_mode,
    )
    family = period.apartment.is_family
    calculate = calculator.costs if family else calculator.calculate
    try:
        result = calculate(calc_period, [_calc_stay(t) for t in tenancies.values()], charges)
    except calculator.NoParticipants as exc:
        raise ApiError(400, "no_participants", str(exc)) from exc
    with transaction.atomic():
        for entry, charge in zip(entries, charges, strict=True):
            _sync_dates(entry, period)
            entry.calculated_usage = charge.usage
            entry.calculated_cost_gross = result.calculated[entry.utility_service_id]
            entry.save()
        if family:
            period.shares.filter(payments__isnull=True).delete()
            return period
        existing = {s.tenancy_id: s for s in period.shares.all()}
        for calc in result.shares:
            share = existing.pop(calc.tenancy_id, None) or Share(
                billing_period=period, tenancy_id=calc.tenancy_id
            )
            share.days_present = calc.days_present
            share.room_weight_snapshot = calc.room_weight
            share.effective_weight_snapshot = calc.effective_weight
            share.excluded_services_json = calc.excluded
            share.media_breakdown_json = {str(k): str(v) for k, v in calc.media.items()}
            share.media_total = calc.media_total
            share.rent_amount = calc.rent
            share.grand_total = calc.media_total + calc.rent + share.manual_adjustment
            _check_total(share)
            if share.pk is None or reset_due_dates or share.due_date is None:
                share.due_date = period.due_date
            if not share.transfer_title:
                share.transfer_title = _transfer_title(
                    period, tenancies[calc.tenancy_id].user.display_name
                )
            _payment_state(share, _paid(share))
            share.save()
        for gone in existing.values():
            if gone.payments.exists():
                raise ApiError(409, "share_has_payments", "A share with payments would be removed")
            gone.delete()
    return period


def publish(
    period: BillingPeriod,
    due_date: date | None = None,
    now: datetime | None = None,
    notify_tenants: bool = True,
    author: User | None = None,
) -> BillingPeriod:
    """Recalculate and publish; the due date defaults to publication + the apartment's days (a
    family has no due date and no shares, so nobody is billed or told).

    Tenants but ``author`` (default: the owner) are told (In-App + e-mail): a bill, or a
    correction when it was published before; on the first publication also about new tariff
    versions it uses (In-App).
    """
    require_draft(period)
    if not period.entries.exists():
        raise ApiError(400, "no_entries", "The period has no utilities")
    now = now or timezone.now()
    # A month published in a family (no due date) billed nobody: after a change of the kind its
    # first bill is not a correction
    correction = period.published_at is not None and period.due_date is not None
    with transaction.atomic():
        # A change to a family (``update_apartment``) looks for unpaid shares: one waits for the
        # other, and the kind is read after the wait
        apartment = Apartment.objects.select_for_update().get(pk=period.apartment_id)
        period.apartment = apartment
        weights = apartment.rooms.filter(is_active=True).aggregate(total=Sum("cost_weight"))
        if weights["total"] != 1 and not apartment.is_family:
            raise ApiError(400, "room_weights_not_one", "Room weights must add up to 1.0000")
        if apartment.is_family:
            period.due_date = None
        else:
            period.due_date = (
                due_date
                or period.due_date
                or timezone.localdate(now) + timedelta(days=apartment.default_payment_due_days)
            )
        recalculate(period, reset_due_dates=due_date is not None)
        period.status = BillingPeriod.Status.PUBLISHED
        period.published_at = now
        period.save()
    if notify_tenants and not apartment.is_family:
        _tell_tenants(period, correction, author or apartment.owner)
    return period


def _tell_tenants(period: BillingPeriod, correction: bool, author: User) -> None:
    """The author published it himself: only the other residents are told."""
    apartment = period.apartment
    url = f"/apartments/{apartment.pk}/billing/{period.pk}"
    # The month's report (R9 of stage 8): a full address, the text also goes out by e-mail
    report_url = (
        f"{settings.SITE_URL}/apartments/{apartment.pk}/reports"
        f"?year={period.year}&month={period.month}"
    )
    shares = list(period.shares.select_related("tenancy__user").exclude(tenancy__user=author))
    for share in shares:
        notify(
            share.tenancy.user,
            Event.BILL_CORRECTED if correction else Event.BILL_PUBLISHED,
            {
                "label": period.label,
                "apartment_name": apartment.name,
                "amount": share.grand_total,
                "remaining": share.remaining_amount,
                "due_date": share.due_date,
                "transfer_title": share.transfer_title,
                "report_url": report_url,
            },
            apartment=apartment,
            related=share,
            action_url=url,
            email=True,
        )
    if correction:
        return
    for entry in period.entries.select_related("tariff_version", "utility_service"):
        tariff = entry.tariff_version
        earlier = TariffVersion.objects.filter(
            utility_service_id=tariff.utility_service_id,
            is_template=False,
            valid_from__lt=tariff.valid_from,
        )
        used_before = tariff.entries.filter(billing_period__status__in=PUBLISHED_STATES).exclude(
            billing_period=period
        )
        if not earlier.exists() or used_before.exists():
            continue
        for share in shares:
            notify(
                share.tenancy.user,
                Event.TARIFF_CHANGED,
                {
                    "tariff_name": tariff.name,
                    "service_name": entry.utility_service.name,
                    "valid_from": tariff.valid_from,
                },
                apartment=apartment,
                related=tariff,
                action_url=url,
            )


def reopen(period: BillingPeriod) -> BillingPeriod:
    """Back to DRAFT for a correction; shares and payments stay."""
    if period.status not in PUBLISHED_STATES:
        raise ApiError(409, "period_not_published", "The period is not published")
    period.status = BillingPeriod.Status.DRAFT
    period.save(update_fields=["status"])
    return period


# --- Shares and payments -----------------------------------------------------------------------


def get_share(user: User, share_id: int, *, write: bool) -> Share:
    """The owner and the managers see and change every share; a participant only reads his own,
    published one. In a family the old shares (with rents, from before the change of the kind)
    are the owner's alone, as ``visible_shares`` shows them to nobody."""
    share = (
        Share.objects.select_related("billing_period__apartment", "tenancy__user")
        .filter(pk=share_id)
        .first()
    )
    if share is None:
        raise ApiError(404, "not_found", "Not found")
    membership = get_membership(user, share.billing_period.apartment_id)
    manages = membership.can_manage(ApartmentModule.BILLING)
    if membership.is_owner or (manages and not membership.apartment.is_family):
        return share
    if write:
        raise ApiError(403, "manager_required", "Only the owner or a manager can do this")
    if share.tenancy.user_id != user.pk or share.billing_period.status not in PUBLISHED_STATES:
        raise ApiError(404, "not_found", "Not found")
    return share


def update_share(share: Share, changes: dict[str, Any]) -> Share:
    """Manual adjustment (draft only, the total may not go below 0), due date, transfer title."""
    if "manual_adjustment" in changes:
        require_draft(share.billing_period)
    with transaction.atomic():
        locked = Share.objects.select_for_update().get(pk=share.pk)
        for field, value in changes.items():
            setattr(locked, field, value)
        locked.grand_total = locked.media_total + locked.rent_amount + locked.manual_adjustment
        _check_total(locked)
        _payment_state(locked, _paid(locked))
        locked.save()
    return locked


def _require_published(period: BillingPeriod) -> None:
    if period.status not in PUBLISHED_STATES:
        raise ApiError(409, "period_not_published", "Payments are recorded on published periods")


def add_payment(
    share: Share, data: PaymentIn, user: User, notify_tenant: bool = True
) -> SharePayment:
    """Record a payment; the tenant is told In-App (unless he recorded it himself)."""
    _require_published(share.billing_period)
    with transaction.atomic():
        locked = Share.objects.select_for_update().get(pk=share.pk)
        payment = SharePayment.objects.create(share=locked, recorded_by=user, **data.model_dump())
        _payment_state(locked, _paid(locked))
        locked.save()
    tenant = share.tenancy.user
    if notify_tenant and tenant.pk != user.pk:
        period = share.billing_period
        notify(
            tenant,
            Event.PAYMENT_RECORDED,
            {
                "payment": payment.amount,
                "label": period.label,
                "remaining": locked.remaining_amount,
                "paid": locked.payment_status == Share.PaymentStatus.PAID,
            },
            apartment=period.apartment,
            related=locked,
            action_url=f"/apartments/{period.apartment_id}/billing/{period.pk}",
        )
    return payment


def get_payment(user: User, payment_id: int) -> SharePayment:
    payment = (
        SharePayment.objects.select_related("share__billing_period").filter(pk=payment_id).first()
    )
    if payment is None:
        raise ApiError(404, "not_found", "Not found")
    get_share(user, payment.share_id, write=True)  # the rule of the share itself
    return payment


def delete_payment(payment: SharePayment) -> None:
    _require_published(payment.share.billing_period)
    with transaction.atomic():
        share = Share.objects.select_for_update().get(pk=payment.share_id)
        payment.delete()
        _payment_state(share, _paid(share))
        share.save()


def overdue_shares(today: date) -> QuerySet[Share]:
    """Shares of published periods past their due date and not paid in full (reminders)."""
    return (
        Share.objects.filter(billing_period__status__in=PUBLISHED_STATES, due_date__lt=today)
        .exclude(payment_status=Share.PaymentStatus.PAID)
        .exclude(billing_period__apartment__kind=ApartmentKind.FAMILY)
    )


def remind_overdue(now: datetime, run: Reminders) -> None:
    """Overdue shares, from 08:00: a reminder (In-App + e-mail) the day after the due date,
    then every 7 days until paid."""
    local = timezone.localtime(now)
    if local.hour < REMINDER_HOUR:
        return
    shares = (
        overdue_shares(local.date())
        .filter(billing_period__apartment__owner__demo=None)
        .select_related("tenancy__user", "billing_period__apartment")
    )
    for share in shares:
        if share.billing_period.apartment.uses(ApartmentModule.BILLING):
            run.attempt(f"payment {share.pk}", partial(_remind_share, share, now))


def _remind_share(share: Share, now: datetime) -> int:
    today = timezone.localdate(now)
    tenant = share.tenancy.user
    last = last_notified(tenant, Event.PAYMENT_OVERDUE, share)
    if last is not None and timezone.localdate(last) > today - timedelta(days=7):
        return 0
    period = share.billing_period
    notify(
        tenant,
        Event.PAYMENT_OVERDUE,
        {
            "label": period.label,
            "remaining": share.remaining_amount,
            "due_date": share.due_date,
            "transfer_title": share.transfer_title,
        },
        apartment=period.apartment,
        related=share,
        action_url=f"/apartments/{period.apartment_id}/billing/{period.pk}",
        email=True,
        now=now,
    )
    return 1


# --- Analytics ---------------------------------------------------------------------------------


def analytics(apartment: Apartment, years: list[int] | None) -> list[dict[str, Any]]:
    """Cost and physical usage per utility and month of the published periods (sub-periods
    summed), for the charts."""
    entries = UtilityEntry.objects.filter(
        billing_period__apartment=apartment, billing_period__status__in=PUBLISHED_STATES
    ).select_related("utility_service", "billing_period")
    if years:
        entries = entries.filter(billing_period__year__in=years)
    series: dict[int, dict[str, Any]] = {}
    for entry in entries.order_by("utility_service__sort_order", "billing_period__date_from"):
        service = entry.utility_service
        line = series.setdefault(
            service.pk,
            {
                "utility_service_id": service.pk,
                "code": service.code,
                "name": service.name,
                "unit": service.unit,
                "points": {},
            },
        )
        key = (entry.billing_period.year, entry.billing_period.month)
        point = line["points"].setdefault(
            key, {"year": key[0], "month": key[1], "usage": Decimal(0), "cost": ZERO}
        )
        point["usage"] += entry.calculated_usage or 0
        cost = entry.override_cost_gross
        point["cost"] += cost if cost is not None else entry.calculated_cost_gross or ZERO
    return [line | {"points": list(line["points"].values())} for line in series.values()]
