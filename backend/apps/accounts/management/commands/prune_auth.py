"""``manage.py prune_auth``: forget what the login no longer needs (stage 9, privacy policy).

Login link requests (IP, hash of the e-mail) older than the rate-limit window, the tokens that
expired or were used more than a day ago, the counted invitations of the past days and the
accounts nobody logged in to for six months. Meant for the reminders timer (every 15 minutes,
next to ``clearsessions``)."""

from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.utils import timezone

from apps.accounts.models import InvitationSent, LinkRequest, MagicLoginToken
from apps.accounts.services import UNCONFIRMED_ACCOUNT_TTL, unconfirmed_accounts
from apps.apartments.models import OwnershipTransfer


class Command(BaseCommand):
    help = "Delete old login link requests, expired or used tokens and unconfirmed accounts."

    def handle(self, *args: Any, **options: Any) -> None:
        now = timezone.now()
        window = now - timedelta(minutes=settings.MAGIC_LINK_RATE_WINDOW_MINUTES)
        requests, _ = LinkRequest.objects.filter(created_at__lt=window).delete()
        day = now - timedelta(days=1)
        tokens, _ = MagicLoginToken.objects.filter(
            Q(expires_at__lt=day) | Q(used_at__lt=day)
        ).delete()
        InvitationSent.objects.filter(created_at__lt=day).delete()
        accounts = 0
        old = unconfirmed_accounts().filter(created_at__lt=now - UNCONFIRMED_ACCOUNT_TTL)
        for user in old.exclude(magic_tokens__expires_at__gt=now).exclude(
            ownership_offers__status=OwnershipTransfer.Status.PENDING
        ):
            try:
                with transaction.atomic():
                    user.ownership_offers.all().delete()
                    user.delete()
                accounts += 1
            except ProtectedError:  # history left after a stay removed in the admin
                continue
        self.stdout.write(
            f"Deleted {requests} link requests, {tokens} tokens, {accounts} unconfirmed accounts"
        )
