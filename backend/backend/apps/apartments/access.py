"""Who may see and change an apartment: membership, the owner role and revoked access.

Every apartment endpoint starts with ``get_membership`` or ``require_owner``.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.conf import settings
from django.db.models import Q, QuerySet

from apps.apartments.models import Apartment
from apps.core.errors import ApiError

if TYPE_CHECKING:
    from apps.accounts.models import User


@dataclass(frozen=True)
class Membership:
    """The relation of the request user to one apartment."""

    apartment: Apartment
    is_owner: bool


def get_membership(user: User, apartment_id: int) -> Membership:
    """404 when the user has nothing to do with the apartment (no IDOR), 403 when every stay
    of theirs there has its access revoked."""
    apartment = Apartment.objects.select_related("owner").filter(pk=apartment_id).first()
    if apartment is None:
        raise ApiError(404, "not_found", "Not found")
    if apartment.owner_id == user.pk:
        return Membership(apartment, is_owner=True)
    revoked = list(apartment.tenancies.filter(user=user).values_list("access_revoked", flat=True))
    if not revoked:
        raise ApiError(404, "not_found", "Not found")
    if all(revoked):
        raise ApiError(403, "access_revoked", "Access to the apartment has been revoked")
    return Membership(apartment, is_owner=False)


def require_owner(user: User, apartment_id: int) -> Apartment:
    membership = get_membership(user, apartment_id)
    if not membership.is_owner:
        raise ApiError(403, "owner_required", "Only the apartment owner can do this")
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


def may_create_apartment(user: User) -> bool:
    """Staff and existing owners create apartments; with public signup anyone (an invited
    tenant does not in private mode). ``MeOut.can_create_apartment`` tells the SPA."""
    return bool(user.is_staff or settings.ALLOW_PUBLIC_SIGNUP or user.owned_apartments.exists())


def is_locked_out(user: User) -> bool:
    """A revoked former tenant with no other access: no Magic Link, no session."""
    revoked = user.tenancies.filter(access_revoked=True).exists()
    return revoked and not member_apartments(user).exists()
