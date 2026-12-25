"""``manage.py smoke_live --base-url http://127.0.0.1:<port> [--probes]``: read-only checks of
the running service, run by ``deploy.sh`` right after the restart, on the real ``backend/.env``.

Requests go straight to gunicorn but carry the ``Host`` of ``SITE_URL`` and
``X-Forwarded-Proto: https``, as they arrive through the hosting proxy. Redirects are not
followed. ``--wait``: retry the first request while gunicorn still loads the app. ``--probes``
adds what depends on the outside world: the SMTP connection with the login (nothing is sent),
the secret of Cloudflare Turnstile and ``SITE_URL`` itself over HTTPS. Nothing is written and no
mail leaves.
"""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from email.message import Message
from http.client import HTTPConnection, HTTPSConnection
from typing import Any
from urllib.parse import urlsplit

from django.conf import settings
from django.core.mail import mailers
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection

from apps.accounts import turnstile

TIMEOUT = 15  # seconds per request
MAX_BODY = 1024 * 1024
MODULE_SCRIPT = re.compile(r'<script\b(?=[^>]*\btype="module")[^>]*\bsrc="([^"]+)"')
STYLESHEET = re.compile(r'<link\b(?=[^>]*\brel="stylesheet")[^>]*\bhref="([^"]+)"')


@dataclass
class Answer:
    status: int
    headers: Message
    body: bytes


def fetch(url: str, headers: dict[str, str]) -> Answer:
    """One GET without following redirects (an https URL checks the certificate)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"not an http(s) URL: {url}")
    kind = HTTPSConnection if parts.scheme == "https" else HTTPConnection
    conn = kind(parts.hostname, parts.port, timeout=TIMEOUT)
    try:
        conn.request("GET", parts.path or "/", headers=headers)
        response = conn.getresponse()
        return Answer(response.status, response.headers, response.read(MAX_BODY))
    finally:
        conn.close()


class Command(BaseCommand):
    help = "Read-only checks of the running service (after a deploy)."
    base = ""
    proxied: dict[str, str]
    script_path = ""  # found by the "page" check

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--base-url", required=True, help="gunicorn, e.g. http://127.0.0.1:8000"
        )
        parser.add_argument(
            "--wait",
            type=int,
            default=0,
            help="seconds to wait for the port to open (gunicorn --preload loads the app first)",
        )
        parser.add_argument("--probes", action="store_true", help="also SMTP and SITE_URL (HTTPS)")

    def handle(self, *args: Any, **options: Any) -> None:
        self.base = options["base_url"].rstrip("/")
        self.proxied = {"Host": urlsplit(settings.SITE_URL).netloc, "X-Forwarded-Proto": "https"}
        self.wait_for_service(options["wait"])
        checks: list[tuple[str, Callable[[], str]]] = [
            ("database", self.database),
            ("page", self.page),
            ("script", self.script),
            ("home", self.home),
            ("api", self.api),
            ("admin static", self.admin_static),
            ("https redirect", self.https_redirect),
        ]
        if options["probes"]:
            checks += [
                ("smtp", self.smtp),
                ("captcha", self.captcha),
                ("public https", self.public_https),
            ]
        failed = []
        for name, check in checks:
            try:
                note = check()
            except Exception as exc:  # every check reports, one failing does not stop the rest
                failed.append(name)
                self.stdout.write(f"FAIL {name}: {exc}")
            else:
                self.stdout.write(f"ok   {name}" + (f" ({note})" if note else ""))
        if failed:
            raise CommandError(f"Smoke test failed: {', '.join(failed)}")

    def get(self, path: str, headers: dict[str, str] | None = None) -> Answer:
        return fetch(self.base + path, self.proxied if headers is None else headers)

    def wait_for_service(self, seconds: int) -> None:
        """Retry the first request while the port is still closed; then the checks report."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                self.get("/api/config/")
            except ConnectionRefusedError:
                time.sleep(1)
            else:
                return

    @staticmethod
    def expect(answer: Answer, status: int) -> None:
        if answer.status != status:
            raise AssertionError(f"HTTP {answer.status}, expected {status}")

    def database(self) -> str:
        connection.ensure_connection()
        return connection.vendor

    def page(self) -> str:
        answer = self.get("/login")  # the app's shell ("/" is the public page for a guest)
        self.expect(answer, 200)
        found = MODULE_SCRIPT.search(answer.body.decode("utf-8", "replace"))
        if not found or not found.group(1).startswith("/" + settings.STATIC_URL.lstrip("/")):
            raise AssertionError("no script from the build in the page (frontend/dist manifest?)")
        self.script_path = found.group(1)
        return self.script_path

    def script(self) -> str:
        if not self.script_path:
            raise AssertionError("no script to load (see page)")
        answer = self.get(self.script_path)
        self.expect(answer, 200)
        return answer.headers.get("Content-Type", "")

    def home(self) -> str:
        """The public page of a guest at "/": its own entry in the manifest (B1 of stage 9)."""
        answer = self.get("/")
        self.expect(answer, 200)
        found = STYLESHEET.search(answer.body.decode("utf-8", "replace"))
        if not found or not found.group(1).startswith("/" + settings.STATIC_URL.lstrip("/")):
            raise AssertionError("no stylesheet from the build in the public page")
        return found.group(1)

    def api(self) -> str:
        answer = self.get("/api/config/")
        self.expect(answer, 200)
        cookies = answer.headers.get_all("Set-Cookie") or []
        csrf = [c for c in cookies if c.startswith(f"{settings.CSRF_COOKIE_NAME}=")]
        if not csrf:
            raise AssertionError("no CSRF cookie")
        if "secure" not in csrf[0].lower().replace(" ", "").split(";"):
            raise AssertionError("the CSRF cookie is not Secure")
        return ""

    def admin_static(self) -> str:
        self.expect(self.get("/static/admin/css/base.css"), 200)
        return ""

    def https_redirect(self) -> str:
        if not settings.SECURE_SSL_REDIRECT:
            return "skipped: SECURE_SSL_REDIRECT=False"
        answer = self.get("/", {"Host": self.proxied["Host"]})
        location = answer.headers.get("Location", "")
        if answer.status != 301 or not location.startswith("https://"):
            raise AssertionError(f"http gives HTTP {answer.status} {location}, expected 301 https")
        return ""

    def smtp(self) -> str:
        mailer = mailers["default"]
        # connect, STARTTLS and, with EMAIL_HOST_USER and a password, log in; nothing is sent
        mailer.open()
        mailer.close()
        username = getattr(mailer, "username", "")
        password = getattr(mailer, "password", "")
        return f"logged in as {username}" if username and password else "connected, no login"

    def captcha(self) -> str:
        """Cloudflare has to know our secret and refuse a made-up token."""
        if not turnstile.enabled():
            return "skipped: no TURNSTILE keys"
        found = turnstile.problems("smoke-live")
        if "invalid-input-response" not in found:
            answer = ", ".join(sorted(found)) or "yes to a made-up token (a test key?)"
            raise AssertionError(f"nobody can sign up or anybody can: Cloudflare says {answer}")
        return ""

    def public_https(self) -> str:
        if urlsplit(settings.SITE_URL).scheme != "https":
            raise AssertionError(f"SITE_URL is not https: {settings.SITE_URL}")
        answer = fetch(settings.SITE_URL + "/api/config/", {})
        if answer.status == 400:  # the DisallowedHost log is silenced (settings.LOGGING)
            raise AssertionError(
                "HTTP 400: Django refused the Host the proxy sent (ALLOWED_HOSTS, SITE_URL)"
            )
        self.expect(answer, 200)
        return str(settings.SITE_URL)
