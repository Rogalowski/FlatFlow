"""``manage.py deliver_notifications [--now ISO]``: Telegram (and WhatsApp) messages.

Meant for a timer every minute (K2 of stage 7): reads the bot's ``/start`` messages (new links),
then sends the waiting deliveries; a failed one waits 1, 5, then 30 minutes. A delivery that
failed for good is only logged (the In-App notification is there anyway).
"""

from datetime import datetime
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from apps.notifications import telegram
from apps.notifications.services import deliver_due, read_telegram


class Command(BaseCommand):
    help = "Send the waiting Telegram / WhatsApp notifications and read new Telegram links."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--now", help="pretend this local time (tests only)")

    def handle(self, *args: Any, **options: Any) -> None:
        now = timezone.now()
        if options["now"]:
            try:
                now = timezone.make_aware(datetime.fromisoformat(options["now"]))
            except ValueError as exc:
                raise CommandError(f"--now: {exc}") from exc
        linked = 0
        try:
            linked = read_telegram(now)
        except Exception as exc:  # the bot is down: still send to WhatsApp (no URL in the log)
            code = exc.code if isinstance(exc, telegram.DeliveryError) else type(exc).__name__
            self.stderr.write(f"Telegram updates failed: {code}")
        sent, failed = deliver_due(now)
        self.stdout.write(f"Linked {linked}, sent {sent}, failed {failed}")
