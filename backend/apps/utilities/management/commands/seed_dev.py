"""``manage.py seed_dev [--owner-email <email>] [--reset | --remove]``: three fictional apartments
to try the app out, on the developer's computer only (``DEBUG=True``).

The ones of the public demo (``apps/demo/sample.py``), in the developer's own account and next to
the real apartments: a family he runs, flatmates he manages the bills for, a rental he does not
live in.

Independent of ``seed_2026`` and ``seed_history``: it changes nothing in "Na Krzywka" and nothing in
the owner's account. Its apartments are known by ``ADDRESS``; ``--reset`` makes them anew (the dates
are relative to today), ``--remove`` only takes them away. The other people have accounts in the
reserved ``.invalid`` domain (they stay for the next run) and no mail is sent.
"""

import argparse
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Language, User
from apps.accounts.services import create_person
from apps.apartments.models import Apartment
from apps.demo import sample
from apps.utilities.management.commands.seed_history import _resolve_target_owner

ADDRESS = "Dane testowe (seed_dev)"
SUFFIX = " (test)"
FAMILY, FLAT, RENTAL = (name + SUFFIX for name in (sample.FAMILY, sample.FLAT, sample.RENTAL))


def account(key: str) -> User:
    if key == sample.CHILD:
        return create_person(key, Language.PL)
    name, last, phone, language = sample.PEOPLE[key]
    email = f"{key}@dev.invalid"
    return User.objects.filter(email=email).first() or User.objects.create_user(
        email, display_name=name, last_name=last, phone=phone, preferred_language=language
    )


class Command(BaseCommand):
    help = "Seed three fictional apartments (family, flatmates, rental) for development."

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--owner-email", type=str, default=None)
        what = parser.add_mutually_exclusive_group()
        what.add_argument(
            "--reset", action="store_true", help="Make the three apartments anew, from today."
        )
        what.add_argument("--remove", action="store_true", help="Only take them away.")

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("seed_dev is only for a developer's computer (DEBUG=True).")
        with transaction.atomic():
            mine = Apartment.objects.filter(address=ADDRESS)
            if options["reset"] or options["remove"]:
                self.stdout.write(f"Removed {sample.wipe(mine)} test apartments")
            if options["remove"]:
                return
            if mine.exists():
                self.stdout.write("The test apartments are already there (--reset: anew)")
                return
            email = _resolve_target_owner(options["owner_email"])
            owner = User.objects.filter(email=email).first()
            if owner is None:
                raise CommandError(f"Owner user {email} not found")
            today = timezone.localdate()
            sample.Sample(owner, account, today, address=ADDRESS, suffix=SUFFIX).build()
        self.stdout.write(f"Seeded {FAMILY}, {FLAT} and {RENTAL} for {email}")
        self.stdout.write(
            "To see them as the others: " + ", ".join(f"{key}@dev.invalid" for key in sample.PEOPLE)
        )
