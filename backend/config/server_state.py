"""What the watcher (``watch_log``) looks at on the server besides its log: the backup, the files
an intruder would change, the disk and the holes known in the installed packages."""

import json
import os
import re
import shutil
import stat
import subprocess  # nosec B404 - one fixed command, no shell
import sys
from collections.abc import Iterator
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from typing import Any, NamedTuple
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils import timezone

# In the home directory: units with their environment, what the shell runs at login (ways back in)
UNITS = (".config/environment.d", ".config/systemd", ".local/share/systemd/user")
LOGIN_FILES = (
    ".bash_aliases",
    ".bash_login",
    ".bash_logout",
    ".bash_profile",
    ".bashrc",
    ".profile",
)
WRITTEN_BY_THE_APP = {"media", "__pycache__"}
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", re.MULTILINE)
OSV = "https://api.osv.dev/v1/query"


class Hole(NamedTuple):
    package: str  # "django 6.1.4"
    ids: str
    fixable: bool  # another release is free of it


def last_backup() -> datetime | None:
    """The newest dump, where ``scripts/backup_db.sh`` keeps them."""
    default = Path.home() / "backups" / settings.BASE_DIR.parent.name
    dumps = Path(os.environ.get("BACKUP_DIR") or default).glob("db-*.dump")
    newest = max((dump.stat().st_mtime for dump in dumps), default=None)
    return (
        None if newest is None else datetime.fromtimestamp(newest, timezone.get_current_timezone())
    )


def changed_files(since: datetime) -> list[str]:
    """Changed after ``since``, though the application itself never changes them. Only a deploy
    does: the code with its packages, its Python and ``backend/.env``, and systemd units; they count
    from the end of the last one. Only the owner does: SSH keys and login files. An alarm wire, not
    a lock: it runs as the same user as a possible intruder."""
    app, home = settings.BASE_DIR.parent, Path.home()
    after = since.timestamp()
    # deploy.sh writes this file when everything else is in place
    deployed = max(after, _changed_at(app / ".deploy-runtime"))
    code = (app / "backend", app / "frontend", Path(sys.base_prefix))
    by_deploy = (*code, *(home / name for name in UNITS))
    found = [path for top in by_deploy for path in _files(top) if _changed_at(path) > deployed]
    by_hand = (*_files(home / ".ssh"), *(home / name for name in LOGIN_FILES))
    found += [path for path in by_hand if _changed_at(path) > after]
    # Escaped: a line break in the name of a file would write its own lines into the mail
    return sorted(ascii(path.as_posix())[1:-1] for path in found)


def _files(top: Path) -> Iterator[Path]:
    """The folders too: a link to a folder is among them, and nobody follows it."""
    for folder, folders, names in os.walk(top):
        folders[:] = [name for name in folders if name not in WRITTEN_BY_THE_APP]
        yield from (Path(folder, name) for name in (*names, *folders))


def _changed_at(path: Path) -> float:
    """0 when it is not there, or neither a file nor a link (a new sshd keeps the sockets of a
    forwarded agent in ``~/.ssh``). Not the time of the content alone: anyone can set that one."""
    try:
        state = path.lstat()
    except OSError:
        return 0
    if not (stat.S_ISREG(state.st_mode) or stat.S_ISLNK(state.st_mode)):
        return 0
    return max(state.st_mtime, state.st_ctime)


def crontab_entries() -> int:
    """The application has none (its tasks are systemd timers); intruders like this place."""
    crontab = shutil.which("crontab")
    if crontab is None:
        return 0
    done = subprocess.run(  # noqa: S603  # nosec B603 - a list of arguments, no shell
        [crontab, "-l"],
        capture_output=True,
        timeout=60,
    )
    lines = done.stdout.decode(errors="replace").splitlines()  # empty when there is no crontab
    return sum(bool(line.strip()) and not line.lstrip().startswith("#") for line in lines)


def free_space() -> int:
    """Percent of the disk with the application."""
    disk = shutil.disk_usage(settings.BASE_DIR)
    return disk.free * 100 // disk.total


def known_holes() -> list[Hole] | None:
    """Published vulnerabilities of the installed packages, None when osv.dev does not answer. It is
    told names and versions of public packages only."""
    lock = (settings.BASE_DIR / "requirements-lock.txt").read_text(encoding="utf-8")
    found = []
    try:
        for name, version in PIN.findall(lock):
            query = {"package": {"ecosystem": "PyPI", "name": name}, "version": version}
            request = Request(  # nosec B310 - a fixed https URL
                OSV, data=json.dumps(query).encode(), headers={"Content-Type": "application/json"}
            )
            with urlopen(request, timeout=30) as response:  # noqa: S310  # nosec B310
                answer = json.loads(response.read())  # {} when nothing is known
            holes = [hole for hole in answer.get("vulns", []) if not hole.get("withdrawn")]
            if holes:
                ids = ", ".join(hole["id"] for hole in holes)
                found.append(Hole(f"{name} {version}", ids, any(map(_fixable, holes))))
    except OSError, HTTPException, ValueError, LookupError, TypeError, AttributeError:
        return None  # no network, or an answer of another shape
    return found


def _fixable(hole: dict[str, Any]) -> bool:
    """A release with the fix is out (a range of the type GIT tells only of a commit), or the
    installed one was planted by an attacker (MAL-...) and has to go."""
    return hole["id"].startswith("MAL-") or any(
        "fixed" in event
        for affected in hole["affected"]
        for span in affected.get("ranges", [])
        if span["type"] == "ECOSYSTEM"
        for event in span["events"]
    )
