"""Accepting an invitation. The person an owner adds by e-mail is only what he typed in; the real
account with that address, if there is one, joins the apartment when the link from the mail is
opened. Otherwise, with public signup, anybody could type a stranger's address to read their name
and phone or to send them bills. A module of its own: it needs ``apartments.services``, which
imports ``accounts.services``."""

import logging
from datetime import date

from django.db import transaction
from django.db.models import ManyToOneRel

from apps.accounts.models import MagicLoginToken, User
from apps.accounts.services import give_account, unconfirmed_accounts
from apps.apartments.models import Apartment, Tenancy
from apps.apartments.services import save_tenancy
from apps.audit.models import AuditEntry
from apps.audit.services import PERSON_FIELDS
from apps.cleaning.models import CleaningTaskAssignment
from apps.core.errors import ApiError
from apps.notifications.models import Notification

logger = logging.getLogger(__name__)

# Goes away with the person: the links, and what the bell collected while nobody could read it
LEFT_BEHIND = (MagicLoginToken, Notification)


def accept(token: MagicLoginToken, today: date) -> User:
    """The account to log in after a link was opened: the user of the link, or, for somebody
    invited, the account with the invited address (a new one, or the one they have already)."""
    person = token.user
    if person.has_account:
        return person
    with transaction.atomic():
        stays = person.tenancies.values_list("apartment", flat=True)
        list(Apartment.objects.select_for_update().filter(pk__in=list(stays)).order_by("pk"))
        # Read again under the lock. Two links of one invitation opened at the same time: the
        # second finds nobody. The owner changing the address at the same time: the link proves
        # only the address it went to, or he could log in to anybody's account
        waiting = User.objects.select_for_update().filter(pk=person.pk, has_account=False).first()
        if waiting is None or waiting.invited_email != token.address:
            raise ApiError(400, "invalid_token", "The link is invalid or has expired")
        account = User.objects.select_for_update().filter(email=token.address).first()
        if account is None:
            give_account(waiting, token.address)
            account = waiting
        elif account.is_active and account.demo_id is None:
            _merge(waiting, account, today)
        else:
            raise ApiError(400, "invalid_token", "The link is invalid or has expired")
    logger.info("Security: invitation of user %s accepted by user %s", person.pk, account.pk)
    return account


def _merge(person: User, account: User, today: date) -> None:
    """The account takes over everything of the invited person, who then disappears. The profile
    of the account stays; only an empty last name or phone is filled in (K7 of stage 7). An
    account nobody has logged in to takes the whole profile from the invitation: anybody may
    have signed the address up, with any name."""
    unused = unconfirmed_accounts().filter(pk=account.pk).exists()
    stays = list(person.tenancies.select_related("apartment"))
    for stay in stays:
        stay.user = account
        if stay.apartment.owner_id == account.pk:  # took the apartment over in the meantime
            stay.role, stay.manages, stay.monthly_rent = Tenancy.Role.OWNER_RESIDENT, [], None
        save_tenancy(stay, today)
    for duty in CleaningTaskAssignment.objects.filter(assigned_users=person):
        duty.assigned_users.add(account)
        duty.assigned_users.remove(person)
    # Every foreign key to a user, so that a new one is not forgotten here
    for relation in User._meta.get_fields(include_hidden=True):
        if not isinstance(relation, ManyToOneRel) or relation.related_model in LEFT_BEHIND:
            continue
        name = relation.field.name
        relation.related_model._base_manager.filter(**{name: person}).update(**{name: account})
    for field in PERSON_FIELDS:  # the change log keeps people as ids in its JSON
        log = AuditEntry.objects.filter(apartment__in={stay.apartment_id for stay in stays})
        for entry in log.filter(**{f"changes__{field}__contains": [person.pk]}):
            old, new = entry.changes[field]
            entry.changes[field] = [account.pk if pk == person.pk else pk for pk in (old, new)]
            entry.save(update_fields=["changes"])
    profile = ("display_name", "preferred_language", "last_name", "phone")
    filled = [f for f in profile if getattr(person, f) and (unused or not getattr(account, f))]
    for field in filled:
        setattr(account, field, getattr(person, field))
    account.save(update_fields=filled)
    person.delete()
