"""WSGI entry point (gunicorn on the server)."""

import logging
import os
import sys
from typing import Any

from django.conf import settings
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()

logger = logging.getLogger(__name__)
# What Python's audit hooks call the start of a program
PROGRAMS = frozenset(
    {
        "_posixsubprocess.fork_exec",
        "os.exec",
        "os.posix_spawn",
        "os.spawn",
        "os.system",
        "pty.spawn",
        "subprocess.Popen",
    }
)


def refuse_programs(event: str, args: tuple[Any, ...]) -> None:
    """The site never starts another program; somebody who got his own code to run in it does so
    first of all (a shell, curl). ``watch_log`` mails the line. An alarm wire, not a lock: code
    that looks for it first goes round it."""
    if event in PROGRAMS:
        # The first two arguments say what; the environment, with the secrets, comes after them
        logger.critical("Security: the web process tried to start a program: %.300r", args[:2])
        raise PermissionError("The web process starts no programs")


if not settings.DEBUG:  # runserver starts itself anew after every change of the code
    sys.addaudithook(refuse_programs)
