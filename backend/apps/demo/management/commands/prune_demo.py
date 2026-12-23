"""``manage.py prune_demo``: the demo copies whose day is over go, with everything in them (stage
14). Meant for the reminders timer, next to ``prune_auth``."""

from typing import Any

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.demo.services import prune


class Command(BaseCommand):
    help = "Delete the demo copies that have expired."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(f"Deleted {prune(timezone.now())} demo copies")
