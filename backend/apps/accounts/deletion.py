"""Deleting an account (K6 of stage 7): what stands in the way, the mailed confirmation and the
anonymization. History stays (purchases, shares, the change log) under the first name; the
account can no longer log in. A module of its own: it needs ``apartments.services``, which
imports ``accounts.services``."""

import logging
from dataclasses import dataclass
from datetime import date

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import MagicLoginToken, User
from apps.accounts.services import check_rate_limit, consume_token, end_sessions, send_link
from apps.apartments.models import OwnershipTransfer, Tenancy
from apps.apartments.services import delete_apartment, is_kept
from apps.cleaning.services import end_swaps_of
from apps.core.errors import ApiError
from apps.notifications.models import NotificationSettings
from apps.usage.models import UsageEvent
from apps.utilities.models import UtilityParticipantShare
from apps.utilities.services.billing import PUBLISHED_STATES

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Blocker:
    """One reason the account cannot go yet; ``apartments``: the names it is about."""

    code: str
    apartments: list[str]


def blockers(user: User, today: date) -> list[Blocker]:
    found: list[Blocker] = []
    # An own apartment with somebody else or with history must be handed over first; the others
    # go with the account, and so does the stay there
    owned = list(user.owned_apartments.order_by("name"))
    kept = [a for a in owned if is_kept(a)]
    living = (
        user.tenancies.exclude(status=Tenancy.Status.ARCHIVED)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
        .exclude(apartment__in=[a for a in owned if a not in kept])
    )
    if living.exists():
        names = sorted(set(living.values_list("apartment__name", flat=True)))
        found.append(Blocker("account_has_tenancy", names))
    if kept:
        found.append(Blocker("account_owns_apartments", [a.name for a in kept]))
    # The owner's claim stays (H2 of stage 10): published bills not paid in full
    unpaid = UtilityParticipantShare.objects.filter(
        tenancy__user=user,
        billing_period__status__in=PUBLISHED_STATES,
        payment_status__in=(
            UtilityParticipantShare.PaymentStatus.UNPAID,
            UtilityParticipantShare.PaymentStatus.PARTIAL,
        ),
    )
    if unpaid.exists():
        names = sorted(set(unpaid.values_list("billing_period__apartment__name", flat=True)))
        found.append(Blocker("account_has_unpaid_shares", names))
    others = User.objects.filter(is_superuser=True, is_active=True).exclude(pk=user.pk)
    if user.is_superuser and not others.exists():
        found.append(Blocker("last_superuser", []))
    return found


def request_deletion(user: User, ip: str, today: date) -> None:
    """Mail the confirmation link (15 minutes), or 409 with the first obstacle."""
    found = blockers(user, today)
    if found:
        raise ApiError(409, found[0].code, "The account cannot be deleted yet")
    check_rate_limit(user.email, ip)
    send_link(user, MagicLoginToken.Purpose.DELETE)


def confirm_deletion(user: User, raw: str, today: date) -> None:
    """The link of the logged-in user deletes his account; anybody else's token is refused
    (and stays valid for its owner)."""
    consume_token(raw, (MagicLoginToken.Purpose.DELETE,), user=user)
    delete_account(user, today)


def delete_account(user: User, today: date) -> None:
    now = timezone.now()
    with transaction.atomic():
        # Locks the account and the superusers: two last superusers cannot both go at once
        list(
            User.objects.select_for_update()
            .filter(Q(pk=user.pk) | Q(is_superuser=True))
            .order_by("pk")
        )
        found = blockers(user, today)
        if found:
            raise ApiError(409, found[0].code, "The account cannot be deleted yet")
        end_swaps_of(user)
        OwnershipTransfer.objects.filter(
            Q(from_user=user) | Q(to_user=user), status=OwnershipTransfer.Status.PENDING
        ).update(status=OwnershipTransfer.Status.CANCELLED, responded_at=now)
        for apartment in user.owned_apartments.all():
            delete_apartment(apartment)  # trial ones only: kept ones were a blocker
        user.notifications.all().delete()
        user.magic_tokens.all().delete()
        NotificationSettings.objects.filter(user=user).delete()
        UsageEvent.objects.filter(user=user).update(user=None)  # the counts stay, not the person
        user.email = f"removed-{user.pk}@removed.invalid"
        user.last_name = user.phone = ""
        user.removed_at = now
        user.is_active = user.is_staff = user.is_superuser = False
        user.save()
        user.groups.clear()
        user.user_permissions.clear()
        end_sessions(user)
    logger.info("Security: account of user %s deleted (anonymized)", user.pk)
