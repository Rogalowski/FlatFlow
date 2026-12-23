"""Who may see and change an apartment: membership, the owner and manager roles, revoked access.

Every apartment endpoint starts with ``get_membership``, ``require_manager`` (one part of the app:
utilities, purchases, cleaning, maintenance, waste) or ``require_owner`` (settings, people, payment
details).
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.conf import settings
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.apartments.models import Apartment, ApartmentKind, ApartmentModule, Tenancy
from apps.core.errors import ApiError

if TYPE_CHECKING:
    from apps.accounts.models import User


EVERYTHING = frozenset(ApartmentModule.values)


@dataclass(frozen=True)
class Membership:
    """The relation of the request user to one apartment. ``manages``: the parts they edit, all of
    them for the owner, the ones picked by the owner for a manager (D2 of stage 13)."""

    apartment: Apartment
    is_owner: bool
    manages: frozenset[str]

    def can_manage(self, part: ApartmentModule) -> bool:
        return part in self.manages


def _granted(user: User) -> dict[int, frozenset[str]]:
    """The parts the user edits as a manager today, by apartment: a stay that is running and not cut
    off, never in a rental (there only the owner edits). A part switched off is nobody's but the
    owner's."""
    today = timezone.localdate()
    stays = (
        Tenancy.objects.filter(user=user, access_revoked=False)
        .exclude(apartment__kind=ApartmentKind.RENTAL)
        .exclude(status=Tenancy.Status.ARCHIVED)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=today), start_date__lte=today)
        .values_list("apartment", "manages", "apartment__modules")
    )
    return {pk: frozenset(manages) & frozenset(used) for pk, manages, used in stays}


def managed_parts(user: User) -> dict[int, frozenset[str]]:
    """What the user may edit in every apartment, in two queries (lists)."""
    owned = Apartment.objects.filter(owner=user).values_list("pk", flat=True)
    return _granted(user) | dict.fromkeys(owned, EVERYTHING)


def managed_ids(user: User, part: ApartmentModule) -> set[int]:
    """The apartments whose ``part`` the user may edit."""
    return {pk for pk, parts in managed_parts(user).items() if part in parts}


def can_manage(user: User, apartment: Apartment, part: ApartmentModule) -> bool:
    return part in _parts(user, apartment)


def _parts(user: User, apartment: Apartment) -> frozenset[str]:
    if apartment.owner_id == user.pk:
        return EVERYTHING
    return _granted(user).get(apartment.pk, frozenset())


def get_membership(user: User, apartment_id: int) -> Membership:
    """404 when the user has nothing to do with the apartment (no IDOR), 403 when every stay
    of theirs there has its access revoked."""
    apartment = Apartment.objects.select_related("owner").filter(pk=apartment_id).first()
    if apartment is None:
        raise ApiError(404, "not_found", "Not found")
    if apartment.owner_id == user.pk:
        return Membership(apartment, is_owner=True, manages=EVERYTHING)
    revoked = list(apartment.tenancies.filter(user=user).values_list("access_revoked", flat=True))
    if not revoked:
        raise ApiError(404, "not_found", "Not found")
    if all(revoked):
        raise ApiError(403, "access_revoked", "Access to the apartment has been revoked")
    return Membership(apartment, is_owner=False, manages=_parts(user, apartment))


def require_owner(user: User, apartment_id: int) -> Apartment:
    membership = get_membership(user, apartment_id)
    if not membership.is_owner:
        raise ApiError(403, "owner_required", "Only the apartment owner can do this")
    return membership.apartment


def require_manager(user: User, apartment_id: int, part: ApartmentModule) -> Apartment:
    """The owner, or a manager of this very part of the app."""
    membership = get_membership(user, apartment_id)
    if not membership.can_manage(part):
        raise ApiError(
            403, "manager_required", "Only the owner or a manager of this part can do this"
        )
    return membership.apartment


def member_apartments(user: User) -> QuerySet[Apartment]:
    """Apartments the user owns or has a stay in that is not revoked."""
    return (
        Apartment.objects.filter(
            Q(owner=user) | Q(tenancies__user=user, tenancies__access_revoked=False)
        )
        .select_related("owner")
        .distinct()
        .order_by("name", "id")
    )


def cut_off(apartment: Apartment) -> set[int]:
    """The ids of the people whose every stay here is revoked (``get_membership`` gives them
    403): no news from the apartment, no swaps and no offers for them."""
    stays = set(apartment.tenancies.values_list("user_id", "access_revoked"))
    let_in = {user_id for user_id, revoked in stays if not revoked}
    return {user_id for user_id, _ in stays} - let_in - {apartment.owner_id}


def may_create_apartment(user: User) -> bool:
    """Staff and existing owners create apartments; with public signup anyone (an invited
    tenant does not in private mode). ``MeOut.can_create_apartment`` tells the SPA."""
    return bool(user.is_staff or settings.ALLOW_PUBLIC_SIGNUP or user.owned_apartments.exists())


def is_locked_out(user: User) -> bool:
    """A revoked former tenant with no other access: no Magic Link, no session. With public
    signup his account stays open, as anybody may have one and create an own apartment; the
    invitation of a person who has not joined yet does not work in any case."""
    if user.has_account and settings.ALLOW_PUBLIC_SIGNUP:
        return False
    revoked = user.tenancies.filter(access_revoked=True).exists()
    return revoked and not member_apartments(user).exists()
