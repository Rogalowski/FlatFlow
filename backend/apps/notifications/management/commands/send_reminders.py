"""``manage.py send_reminders [--now ISO]``: overdue payments, cleaning, maintenance, waste, and
in January closing the year of the shared purchases.

Meant for a timer every 15-30 minutes: every reminder is sent once per its window (the stored
notifications are the record), so running it more often never sends twice. A failing item is
logged and skipped; the command then ends with an error so the timer shows it.
"""

from datetime import datetime
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from apps.cleaning.services import remind as remind_cleaning
from apps.expenses.services import remind as close_purchases
from apps.maintenance.services import remind as remind_maintenance
from apps.notifications.services import Reminders
from apps.utilities.services.billing import remind_overdue
from apps.waste.services import remind as remind_waste


class Command(BaseCommand):
    help = "Send the due reminders and close the year of purchases; safe to run often."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--now",
            help="pretend this local time, e.g. 2026-12-20T18:05 (tests only: the time is "
            "stored as the sending time, a future one silences real reminders until then)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        now = timezone.now()
        if options["now"]:
            try:
                now = timezone.make_aware(datetime.fromisoformat(options["now"]))
            except ValueError as exc:
                raise CommandError(f"--now: {exc}") from exc
        names = ("payments", "cleaning", "maintenance", "waste", "purchases")
        runs = {name: Reminders() for name in names}
        remind_overdue(now, runs["payments"])
        remind_cleaning(now, runs["cleaning"])
        remind_maintenance(now, runs["maintenance"])
        remind_waste(now, runs["waste"])
        close_purchases(now, runs["purchases"])
        self.stdout.write("Reminders sent: " + ", ".join(f"{k} {r.sent}" for k, r in runs.items()))
        failed = sum(r.failed for r in runs.values())
        if failed:
            raise CommandError(f"{failed} reminder(s) failed, see the log")
