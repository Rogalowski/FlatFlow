"""``manage.py backup_alert``: tell the superusers by mail that the database backup failed.

``backend/scripts/backup_db.sh`` calls it on any error (the nightly systemd timer runs the script).
"""

import socket
from typing import Any

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError
from django.template.loader import render_to_string
from django.utils import timezone

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Mail the active superusers that the database backup failed."

    def handle(self, *args: Any, **options: Any) -> None:
        # Only columns of the first migration: deploy.sh runs this with the new code before
        # migrate (a failed backup before the migrations), on the old schema
        recipients = list(
            User.objects.filter(is_superuser=True, is_active=True)
            .exclude(email="")
            .only("email", "display_name", "preferred_language")
        )
        if not recipients:
            raise CommandError("No active superuser with an e-mail address to alert")
        context = {
            "app_name": settings.APP_NAME,
            "host": socket.gethostname(),
            "time": timezone.localtime().strftime("%Y-%m-%d %H:%M"),
        }
        for user in recipients:
            text = render_to_string(
                f"ops/backup_failed.{user.preferred_language}.txt", {**context, "user": user}
            )
            subject, body = text.split("\n", 1)
            send_mail(" ".join(subject.split()), body.strip() + "\n", None, [user.email])
        self.stdout.write(f"Backup alert sent to {len(recipients)} superuser(s)")
