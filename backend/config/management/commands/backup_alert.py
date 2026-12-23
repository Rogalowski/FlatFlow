"""``manage.py backup_alert``: tell the superusers by mail that the database backup failed.

``backend/scripts/backup_db.sh`` calls it on any error (the nightly systemd timer runs the script).
"""

from typing import Any

from django.core.management.base import BaseCommand
from django.utils import timezone

from config.ops_mail import mail_superusers


class Command(BaseCommand):
    help = "Mail the active superusers that the database backup failed."

    def handle(self, *args: Any, **options: Any) -> None:
        when = timezone.localtime().strftime("%Y-%m-%d %H:%M")
        sent = mail_superusers("backup_failed", {"time": when})
        self.stdout.write(f"Backup alert sent to {sent} superuser(s)")
