"""The payment details of an apartment (account, recipient, BLIK): where everybody's money goes.

Whoever sits down at the owner's unlocked computer could put an account of his own there. So new
details need a code from the owner's mailbox, and those who pay are told (G16 of stage 16)."""

import logging
from datetime import date
from typing import Any

from django.db.models import QuerySet

from apps.accounts.models import MagicLoginToken, User
from apps.accounts.services import check_rate_limit, send_approval_code, use_approval_code
from apps.apartments.models import Apartment
from apps.notifications.models import Notification
from apps.notifications.services import members, notify
from apps.utilities.models import UtilityParticipantShare

logger = logging.getLogger(__name__)
FIELDS = ("bank_account_iban", "bank_recipient_name", "blik_phone")
PURPOSE = MagicLoginToken.Purpose.PAYEE


def new_details(apartment: Apartment, changes: dict[str, Any]) -> dict[str, str] | None:
    """All three fields as they would be after ``changes``; ``None`` when they stay the same."""
    now = {field: str(getattr(apartment, field)) for field in FIELDS}
    new = now | {field: changes[field] for field in FIELDS if field in changes}
    return new if new != now else None


def needs_code(apartment: Apartment) -> bool:
    """Always but for the first details of an apartment where nobody except its owner has ever
    had a stay: nobody pays there yet. The demo sends no mail and nobody pays in it."""
    if apartment.owner.demo_id is not None:
        return False
    empty = not any(getattr(apartment, field) for field in FIELDS)
    return not empty or apartment.tenancies.exclude(user=apartment.owner_id).exists()


def request_code(user: User, apartment: Apartment, changes: dict[str, Any], ip: str) -> None:
    """Mail the owner a code for the new details, which the mail shows; nothing is saved yet. No
    mail when they need no code."""
    details = new_details(apartment, changes)
    if details is None or not needs_code(apartment):
        return
    check_rate_limit(f"payee:{user.pk}", ip)
    iban = details["bank_account_iban"]
    context = {
        "account": " ".join(iban[i : i + 4] for i in range(0, len(iban), 4)),
        "recipient_name": " ".join(details["bank_recipient_name"].split()),
        "blik": details["blik_phone"],
    }
    send_approval_code(user, apartment, PURPOSE, _subject(details), "payee_code", context)


def approve(user: User, apartment: Apartment, details: dict[str, str], code: str) -> None:
    """Use the code up, or 400; not inside a transaction (``use_approval_code``)."""
    use_approval_code(user, apartment, PURPOSE, _subject(details), code)


def _subject(details: dict[str, str]) -> list[str]:
    return [details[field] for field in FIELDS]


def tell(
    user: User, apartment: Apartment, owed: QuerySet[UtilityParticipantShare], today: date
) -> None:
    """The new details are saved: tell the owner (by e-mail whatever his settings say, somebody
    else may have changed those too), the residents and the people with an unpaid bill in ``owed``.
    Only the last digits: the text also goes through Telegram and WhatsApp. The names stay on one
    line: what somebody typed must not look like our own words."""
    logger.info(
        "Security: payment details of apartment %s changed by user %s", apartment.pk, user.pk
    )
    debtors = User.objects.filter(
        is_active=True, pk__in=owed.filter(tenancy__access_revoked=False).values("tenancy__user")
    )
    for person in {p.pk: p for p in [user, *members(apartment, today), *debtors]}.values():
        mine = person.pk == user.pk
        notify(
            person,
            Notification.Event.PAYEE_CHANGED,
            {
                "mine": mine,
                "owner_name": " ".join(user.display_name.split()),
                "apartment_name": " ".join(apartment.name.split()),
                "account": apartment.bank_account_iban[-4:],
                "blik": apartment.blik_phone[-3:],
            },
            apartment=apartment,
            related=apartment,
            action_url=f"/apartments/{apartment.pk}/{'settings' if mine else 'billing'}",
            email=True,
            obligatory=mine,
        )
