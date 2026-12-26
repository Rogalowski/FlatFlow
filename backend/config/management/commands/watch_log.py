"""``manage.py watch_log``: read the server log (journald), look for traces of a break-in and tell
the superusers by mail.

Two timers run it (deploy.sh). Every 10 minutes it looks at the last hour and writes only when
something is wrong: an error, a failed background task, a door closed by the limit of the whole
server, many suspicious requests, files changed after the deploy or a full disk; while that goes
on, once an hour.
With ``--daily`` it always writes, also about the backup and the holes known in the packages: a day
without that mail means that the timers, the mail or the server do not work. Of the log the mails
carry only counts: the addresses stay there."""

import re
import shutil
import subprocess  # nosec B404 - one fixed command, no shell
from argparse import ArgumentParser
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import unconfirmed_accounts
from apps.demo.models import DemoCopy
from config import server_state
from config.ops_mail import mail_superusers

HOUR = timedelta(hours=1)
QUIET = timedelta(minutes=55)  # the run an hour after a mail writes again
MANY = 40  # suspicious lines in an hour; a few come from people with an old link
LOW_DISK = 5  # percent left
WATCH = "-watch"
TASKS = ("", "-reminders", "-deliver", "-backup", WATCH, "-report")
TOLD = "Alert sent to "  # the command's own line in the log: the next mail waits an hour
# From the start of a line: the rest of it may be what a visitor has sent
SERIOUS = {
    # An exception that somebody logged (also behind a 500), gunicorn about its workers
    "errors": r"Traceback \(most recent call last\):|\[[^\]]+\] \[\d+\] \[(?:ERROR|CRITICAL)\] ",
    "tasks": r"\S+\.service: Failed with result ",  # systemd about a timer's command
    "closed": r"Security: (?:sign-up|demo) limit of the server ",
    # Nobody can sign up by e-mail: a wrong secret of Turnstile, or Cloudflare does not answer
    "captcha": r"Security: captcha not checked ",
    "programs": r"Security: the web process tried to start a program",  # config/wsgi.py
}
SUSPICIOUS = {
    "limits": r"Security: (?:rate|daily invitation) limit ",
    "floods": r"Security: request limit ",  # config/middleware.py
    "bots": r"Security: captcha refused ",
    # The links and the codes from the mails, the ways back from Google
    "links": r"Security: (?:(?:unknown, used or expired link|link) token"
    r"|(?:wrong )?(?:login|approval) code|Google login) ",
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


def look(service: str, start: datetime, end: datetime) -> dict[str, Any]:
    """What both mails tell about that time."""
    lines = read_log(service, start, end)
    counts = count(lines)
    changed, crontab = server_state.changed_files(start), server_state.crontab_entries()
    break_in = bool(changed or crontab or counts["programs"])
    disk = server_state.free_space()
    return {
        "service": service,
        "start": start,
        "end": end,
        "silent": not any(lines),  # a timer writes every minute: the log cannot be read
        "counts": counts,
        "suspicious": sum(counts[kind] for kind in SUSPICIOUS),
        "changed": changed,
        "crontab": crontab,
        "break_in": break_in,
        "disk": disk,
        "disk_low": disk < LOW_DISK,
        "trouble": break_in or disk < LOW_DISK or any(counts[kind] for kind in SERIOUS),
    }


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
        seen = look(service, now - HOUR, now)
        if seen["trouble"] or seen["suspicious"] >= MANY:
            self.stdout.write(f"{TOLD}{mail_superusers('log_alert', seen)} superuser(s)")

    def _report(self, service: str, now: datetime) -> None:
        day = now - timedelta(days=1)
        seen = look(service, day, now)
        backup, holes = server_state.last_backup(), server_state.known_holes()
        backup_late = backup is None or backup < now - timedelta(hours=26)
        outdated = any(hole.fixable for hole in holes or ())  # the others: nothing to do yet
        accounts = User.objects.filter(has_account=True, demo=None, created_at__gte=day)
        context = {
            **seen,
            "trouble": seen["trouble"] or seen["silent"] or backup_late or outdated,
            "backup": backup,
            "backup_late": backup_late,
            "holes": holes,
            "outdated": outdated,
            "accounts": accounts.count(),
            "unconfirmed": unconfirmed_accounts().filter(created_at__gte=day).count(),
            "demos": DemoCopy.objects.filter(created_at__gte=day).count(),
        }
        sent = mail_superusers("daily_report", context)
        self.stdout.write(f"Report sent to {sent} superuser(s)")
