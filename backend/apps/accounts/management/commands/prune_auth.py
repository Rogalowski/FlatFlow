"""``manage.py prune_auth``: forget what the login no longer needs (stage 9, privacy policy).

Login link requests (IP, hash of the e-mail) older than the rate-limit window and the tokens
that expired or were used more than a day ago. Meant for the reminders timer (every 15 minutes,
next to ``clearsessions``)."""

from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import LinkRequest, MagicLoginToken


class Command(BaseCommand):
    help = "Delete old login link requests and expired or used Magic Link tokens."

    def handle(self, *args: Any, **options: Any) -> None:
        now = timezone.now()
        window = now - timedelta(minutes=settings.MAGIC_LINK_RATE_WINDOW_MINUTES)
        requests, _ = LinkRequest.objects.filter(created_at__lt=window).delete()
        day = now - timedelta(days=1)
        tokens, _ = MagicLoginToken.objects.filter(
            Q(expires_at__lt=day) | Q(used_at__lt=day)
        ).delete()
        self.stdout.write(f"Deleted {requests} link requests, {tokens} tokens")
