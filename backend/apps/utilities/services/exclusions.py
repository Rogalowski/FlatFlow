"""Rules of utility opt-outs (exclusions)."""

from typing import Any

from django.db.models import Q

from apps.accounts.models import User
from apps.apartments.access import get_membership
from apps.apartments.models import ApartmentModule, Tenancy
from apps.core.errors import ApiError
from apps.utilities.models import TenancyUtilityExclusion, UtilityService
from apps.utilities.schemas import ExclusionIn


def get_tenancy(user: User, tenancy_id: int, *, write: bool) -> Tenancy:
    """The stay, if the user may see its exclusions (a manager or the person) or change them
    (a manager)."""
    tenancy = Tenancy.objects.filter(pk=tenancy_id).first()
    if tenancy is None:
        raise ApiError(404, "not_found", "Not found")  # same answer as a foreign apartment
    membership = get_membership(user, tenancy.apartment_id)
    manages = membership.can_manage(ApartmentModule.BILLING)
    if not manages and (write or tenancy.user_id != user.pk):
        raise ApiError(403, "manager_required", "Only the owner or a manager can do this")
    return tenancy


def get_exclusion(tenancy: Tenancy, exclusion_id: int) -> TenancyUtilityExclusion:
    exclusion = tenancy.exclusions.select_related("utility_service").filter(pk=exclusion_id).first()
    if exclusion is None:
        raise ApiError(404, "not_found", "Exclusion not found")
    return exclusion


def save_exclusion(exclusion: TenancyUtilityExclusion) -> TenancyUtilityExclusion:
    """Validate the dates and that ranges of one utility in one stay do not overlap, then save."""
    if exclusion.valid_to is not None and exclusion.valid_to < exclusion.valid_from:
        raise ApiError(400, "invalid_dates", "valid_to is before valid_from")
    overlapping = TenancyUtilityExclusion.objects.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=exclusion.valid_from),
        tenancy_id=exclusion.tenancy_id,
        utility_service_id=exclusion.utility_service_id,
    ).exclude(pk=exclusion.pk)
    if exclusion.valid_to is not None:
        overlapping = overlapping.filter(valid_from__lte=exclusion.valid_to)
    if overlapping.exists():
        raise ApiError(409, "exclusion_overlap", "The utility is already excluded in these dates")
    exclusion.save()
    return exclusion


def add_exclusion(tenancy: Tenancy, data: ExclusionIn) -> TenancyUtilityExclusion:
    service = UtilityService.objects.filter(
        pk=data.utility_service_id, apartment_id=tenancy.apartment_id
    ).first()
    if service is None:
        raise ApiError(404, "not_found", "Utility not found")
    if not service.allow_opt_out:
        raise ApiError(400, "opt_out_not_allowed", "This utility does not allow opting out")
    exclusion = TenancyUtilityExclusion(
        tenancy=tenancy,
        utility_service=service,
        valid_from=data.valid_from,
        valid_to=data.valid_to,
        reason=data.reason,
    )
    return save_exclusion(exclusion)


def update_exclusion(
    exclusion: TenancyUtilityExclusion, changes: dict[str, Any]
) -> TenancyUtilityExclusion:
    for field, value in changes.items():
        setattr(exclusion, field, value)
    return save_exclusion(exclusion)
