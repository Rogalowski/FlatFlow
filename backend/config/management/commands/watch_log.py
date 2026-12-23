"""``manage.py watch_log``: read the server log (journald) and tell the superusers by mail.

Two timers run it (deploy.sh). Every 10 minutes it looks at the last hour and writes only when
something is wrong: an error, a failed background task, a door closed by the limit of the whole
server or many suspicious requests; while that goes on, once an hour.
With ``--daily`` it always writes, also about the backup: a day without that mail means that the
timers, the mail or the server do not work. The mails carry only counts: the addresses stay in
the log."""

import os
import re
import shutil
import subprocess  # nosec B404 - one fixed command, no shell
from argparse import ArgumentParser
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import unconfirmed_accounts
from apps.demo.models import DemoCopy
from config.ops_mail import mail_superusers

HOUR = timedelta(hours=1)
QUIET = timedelta(minutes=55)  # the run an hour after a mail writes again
MANY = 40  # suspicious lines in an hour; a few come from people with an old link
WATCH = "-watch"
TASKS = ("", "-reminders", "-deliver", "-backup", WATCH, "-report")
TOLD = "Alert sent to "  # the command's own line in the log: the next mail waits an hour
# From the start of a line: the rest of it may be what a visitor has sent
SERIOUS = {
    # An exception that somebody logged (also behind a 500), gunicorn about its workers
    "errors": r"Traceback \(most recent call last\):|\[[^\]]+\] \[\d+\] \[(?:ERROR|CRITICAL)\] ",
    "tasks": r"\S+\.service: Failed with result ",  # systemd about a timer's command
    "closed": r"Security: (?:sign-up|demo) limit of the server ",
}
SUSPICIOUS = {
    "limits": r"Security: (?:rate|daily invitation) limit ",
    "links": r"Security: (?:unknown, used or expired link|link) token ",
    # Django about a refused CSRF check; elsewhere it is the noise of scanners
    "forms": r"Forbidden \(.+\): /api/",
    "refused": r"Security: refused ",
}
KINDS = {kind: re.compile(pattern) for kind, pattern in (SERIOUS | SUSPICIOUS).items()}


def read_log(
    service: str, start: datetime, end: datetime, tasks: Iterable[str] = TASKS
) -> list[str]:
    journalctl = shutil.which("journalctl")
    if journalctl is None:
        raise CommandError("journalctl not found: this command is for the server")
    span = (f"--since=@{start.timestamp():.0f}", f"--until=@{end.timestamp():.0f}")
    units = [f"--user-unit={service}{task}" for task in tasks]
    done = subprocess.run(  # noqa: S603  # nosec B603 - a list of arguments, no shell
        [journalctl, "--user", "--quiet", "--output=cat", *span, *units],
        capture_output=True,
        check=True,
        timeout=60,
    )
    # Not splitlines(): it also cuts at characters that a visitor may put into a line
    return done.stdout.decode(errors="replace").split("\n")


def count(lines: Iterable[str]) -> Counter[str]:
    return Counter(kind for line in lines for kind, form in KINDS.items() if form.match(line))


def is_wrong(counts: Counter[str]) -> bool:
    return any(counts[kind] for kind in SERIOUS) or sum(counts[k] for k in SUSPICIOUS) >= MANY


def last_backup() -> datetime | None:
    """The newest dump, where ``scripts/backup_db.sh`` keeps them."""
    default = Path.home() / "backups" / settings.BASE_DIR.parent.name
    dumps = Path(os.environ.get("BACKUP_DIR") or default).glob("db-*.dump")
    newest = max((dump.stat().st_mtime for dump in dumps), default=None)
    return (
        None if newest is None else datetime.fromtimestamp(newest, timezone.get_current_timezone())
    )


class Command(BaseCommand):
    help = "Mail the superusers what the server log says: on trouble, or always with --daily."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--service", required=True, help="systemd unit, e.g. flatflow-prod")
        parser.add_argument("--daily", action="store_true", help="the report of the last 24 hours")

    def handle(self, *args: Any, service: str, daily: bool, **options: Any) -> None:
        now = timezone.localtime()
        if daily:
            self._report(service, now)
            return
        if any(line.startswith(TOLD) for line in read_log(service, now - QUIET, now, [WATCH])):
            return
        counts = count(read_log(service, now - HOUR, now))
        if not is_wrong(counts):
            return
        context = {"counts": counts, "start": now - HOUR, "end": now, "service": service}
        self.stdout.write(f"{TOLD}{mail_superusers('log_alert', context)} superuser(s)")

    def _report(self, service: str, now: datetime) -> None:
        day = now - timedelta(days=1)
        lines = read_log(service, day, now)
        counts = count(lines)
        silent = not any(lines)  # a timer writes every minute: the log cannot be read
        backup = last_backup()
        backup_late = backup is None or backup < now - timedelta(hours=26)
        accounts = User.objects.filter(has_account=True, demo=None, created_at__gte=day)
        context = {
            "counts": counts,
            "suspicious": sum(counts[kind] for kind in SUSPICIOUS),
            "silent": silent,
            "trouble": silent or backup_late or any(counts[kind] for kind in SERIOUS),
            "backup": backup,
            "backup_late": backup_late,
            "accounts": accounts.count(),
            "unconfirmed": unconfirmed_accounts().filter(created_at__gte=day).count(),
            "demos": DemoCopy.objects.filter(created_at__gte=day).count(),
            "service": service,
        }
        sent = mail_superusers("daily_report", context)
        self.stdout.write(f"Report sent to {sent} superuser(s)")
