"""The process that serves the site starts no programs (S22 of docs/SECURITY_AUDIT.md)."""

import subprocess
import sys

from django.conf import settings

from config.management.commands import watch_log

# In a process of its own: an audit hook stays until the end of the process
ATTEMPTS = """
import os, subprocess, sys
from config.wsgi import application

command = [sys.executable, "-c", "print('started')"]
for start in (
    lambda: subprocess.run(command, env={"SECRET_KEY": "hunter2"}),
    lambda: os.system("echo started"),
    lambda: os.popen("echo started"),
    lambda: os.execv(sys.executable, command),
):
    try:
        start()
    except PermissionError as exc:
        print(exc)
"""


def test_whoever_runs_code_in_the_web_process_gets_no_shell_and_leaves_a_trace() -> None:
    done = subprocess.run(  # noqa: S603 - the fixed code above
        [sys.executable, "-c", ATTEMPTS],
        cwd=settings.BASE_DIR,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.stdout.splitlines() == ["The web process starts no programs"] * 4, done.stderr
    assert watch_log.count(done.stderr.splitlines()) == {"programs": 4}
    assert "echo started" in done.stderr
    assert "hunter2" not in done.stderr


def test_no_code_of_the_site_would_start_a_program() -> None:
    """It would work on a developer's computer and in the tests, and fail on the server."""
    of_commands = ("/management/", "/tests/", "config/server_state.py", "config/wsgi.py")
    starting = [
        path.as_posix()
        for folder in ("apps", "config")
        for path in (settings.BASE_DIR / folder).rglob("*.py")
        if "subprocess" in path.read_text(encoding="utf-8")
    ]
    assert [path for path in starting if not any(part in path for part in of_commands)] == []
