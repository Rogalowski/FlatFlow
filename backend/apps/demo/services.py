"""The public demo (stage 14): a visitor's own copy of the example apartments (``sample.py``) for a
day, without an e-mail address.

What keeps it apart from the real accounts: its people have made-up addresses nobody can log in
with or invite (``accounts.services``), nothing leaves the server, and what a visitor may not do
goes through ``refuse_demo``. What keeps it small: the limits below.
"""

import logging
from datetime import date, datetime, timedelta
from ipaddress import IPv6Address, ip_address, ip_network

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts.models import Language, User
from apps.accounts.services import check_rate_limit, create_person
from apps.apartments.models import Apartment
from apps.core.errors import ApiError
from apps.demo.models import DemoCopy
from apps.demo.sample import CHILD, PEOPLE, Sample, wipe

logger = logging.getLogger(__name__)

LIFETIME = timedelta(hours=24)
MAX_COPIES = 50  # at a time on the server
MAX_PER_NETWORK = 5  # at a time, next to the rate limit of new ones (as for login links)
MAX_WRITES = 300  # changes and PDF files of one copy
VISITOR = "Mieszko"  # the king of the logo
ADDRESS = {Language.PL: "ul. Przykładowa 1", Language.EN: "1 Example Street"}


def network_of(ip: str) -> str:
    """The address, or the /64 of an IPv6 one: one visitor has all of it."""
    try:
        address = ip_address(ip)
    except ValueError:
        return ip[:45]
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped:  # "::ffff:203.0.113.7": all of them share one /64
            return str(address.ipv4_mapped)
        return str(ip_network((address, 64), strict=False).network_address)
    return str(address)


def start(language: str, ip: str, now: datetime) -> User:
    """A new copy; returns the visitor's account. The copy is counted before it is filled: of
    requests at the same time none slips past the limits."""
    if not settings.ALLOW_DEMO:
        raise ApiError(403, "demo_disabled", "The demo is switched off")
    network = network_of(ip)
    check_rate_limit(f"demo:{network}", ip)
    prune(now)
    copy = DemoCopy.objects.create(network=network, expires_at=now + LIFETIME)
    try:
        if DemoCopy.objects.filter(network=network).count() > MAX_PER_NETWORK:
            raise ApiError(429, "demo_full", "Too many demos from this network")
        if DemoCopy.objects.count() > MAX_COPIES:
            logger.warning("Security: demo limit of the server hit from %s", network)
            raise ApiError(503, "demo_full", "Too many demos at the moment")
        with transaction.atomic():
            visitor = _fill(copy, language, timezone.localdate(now))
    except Exception:
        copy.delete()
        raise
    logger.info("Demo copy %s started", copy.pk)
    return visitor


def _fill(copy: DemoCopy, language: str, today: date) -> User:
    def person(key: str) -> User:
        if key == CHILD:
            return create_person(CHILD, language, copy)
        name, last, phone, own_language = PEOPLE[key]
        return create_person(
            name, own_language, copy, has_account=True, last_name=last, phone=phone
        )

    visitor = create_person(VISITOR, language, copy, has_account=True)
    address = ADDRESS[Language(language)]
    Sample(visitor, person, today, language=language, address=address).build()
    return visitor


def spend(copy_id: int) -> None:
    """Count one change (or PDF) of the copy; 429 when it has had its share."""
    if not DemoCopy.objects.filter(pk=copy_id, writes__lt=MAX_WRITES).update(
        writes=F("writes") + 1
    ):
        raise ApiError(429, "demo_limit", "Too many changes in this demo")


def end(copy_id: int, now: datetime) -> None:
    """The visitor has finished: the copy goes now, or with the next ``prune`` if it cannot."""
    DemoCopy.objects.filter(pk=copy_id).update(expires_at=now)
    prune(now)


def prune(now: datetime) -> int:
    """Delete the expired copies, each on its own: one that fails is logged and stays for the next
    run. Returns how many went."""
    gone = 0
    for pk in list(DemoCopy.objects.filter(expires_at__lte=now).values_list("pk", flat=True)):
        try:
            gone += _delete(pk)
        except Exception:
            logger.exception("Demo copy %s could not be deleted", pk)
    return gone


@transaction.atomic
def _delete(pk: int) -> int:
    # Skipped when another run (the timer, a new visitor) is deleting it at the moment
    copy = DemoCopy.objects.select_for_update(skip_locked=True).filter(pk=pk).first()
    if copy is None:
        return 0
    wipe(Apartment.objects.filter(owner__demo=copy))
    copy.people.all().delete()
    copy.delete()
    return 1
