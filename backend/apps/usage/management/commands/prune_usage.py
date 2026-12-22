"""``manage.py prune_usage``: usage events older than 180 days go (H9 of stage 10, privacy
policy). Meant for the reminders timer, next to ``prune_auth``."""

from typing import Any

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.usage.services import prune


class Command(BaseCommand):
    help = "Delete usage events older than 180 days."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(f"Deleted {prune(timezone.now())} usage events")
