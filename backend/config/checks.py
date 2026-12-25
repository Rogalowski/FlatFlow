"""Checks of the server configuration, run only by ``manage.py check --deploy``.

``deploy.sh`` runs them on the real ``backend/.env`` before migrating: an error stops the deploy
while the old version keeps running. Each error is a setting the site would not work with (links
in mails, every request refused, mails rejected, the hosting proxy not trusted) or a hole (a
placeholder left from the template, login links in API answers).
"""

from email.utils import parseaddr
from typing import Any
from urllib.parse import urlsplit

from django.conf import settings
from django.core.checks import CheckMessage, Error, Tags, Warning, register
from django.http.request import validate_host

from apps.core import crypto

PLACEHOLDER = "CHANGE_ME"  # backend/scripts/init_dev_env.py --example


@register(Tags.security, deploy=True)
def check_server_settings(**kwargs: Any) -> list[CheckMessage]:
    messages: list[CheckMessage] = []
    if settings.DEBUG:
        messages.append(
            Error(
                "DEBUG is on: mails go to the console and the pages load scripts from the Vite "
                "dev server.",
                hint="DEBUG=False",
                id="flatflow.E001",
            )
        )
    if settings.MAGIC_LINK_IN_RESPONSE:
        messages.append(
            Error(
                "MAGIC_LINK_IN_RESPONSE is on: anyone could log in as anybody by typing the "
                "e-mail address.",
                id="flatflow.E006",
            )
        )
    site = urlsplit(settings.SITE_URL)
    if site.scheme != "https":
        messages.append(
            Error(
                "SITE_URL is not https: the links in mails would open the site without TLS.",
                hint="SITE_URL=https://<domain>",
                id="flatflow.E002",
            )
        )
    if not site.hostname or not validate_host(site.hostname, settings.ALLOWED_HOSTS):
        messages.append(
            Error(
                "The host of SITE_URL is not in ALLOWED_HOSTS: Django would refuse every request.",
                hint="ALLOWED_HOSTS=<domain of SITE_URL>",
                id="flatflow.E003",
            )
        )
    mail_options = settings.MAILERS["default"].get("OPTIONS")
    secrets = {
        "SECRET_KEY": settings.SECRET_KEY,
        "GOOGLE_CLIENT_SECRET": settings.GOOGLE_CLIENT_SECRET,
        "TURNSTILE_SECRET_KEY": settings.TURNSTILE_SECRET_KEY,
        "the DATABASE_URL password": settings.DATABASES["default"].get("PASSWORD"),
        "EMAIL_HOST_PASSWORD": mail_options.get("password")
        if isinstance(mail_options, dict)
        else None,
    }
    for name, value in secrets.items():
        if PLACEHOLDER in str(value or ""):
            messages.append(
                Error(
                    f"{name} is still the template placeholder {PLACEHOLDER}.",
                    id="flatflow.E004",
                )
            )
    if settings.DONATE_URL and urlsplit(settings.DONATE_URL).scheme != "https":
        messages.append(
            Error(
                "DONATE_URL is not an https address: every page would show a broken link.",
                hint="DONATE_URL=https://... or empty (no link)",
                id="flatflow.E009",
            )
        )
    if bool(settings.GOOGLE_CLIENT_ID) != bool(settings.GOOGLE_CLIENT_SECRET):
        messages.append(
            Error(
                "Only one of GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET is set: there would be no "
                "login with Google.",
                hint="both from Google Cloud (README, server, step 10) or both empty",
                id="flatflow.E010",
            )
        )
    if bool(settings.TURNSTILE_SITE_KEY) != bool(settings.TURNSTILE_SECRET_KEY):
        messages.append(
            Error(
                "Only one of TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY is set: nothing would "
                "keep bots off the sign-up form.",
                hint="both from Cloudflare (README, server, step 11) or both empty",
                id="flatflow.E011",
            )
        )
    if parseaddr(settings.DEFAULT_FROM_EMAIL)[1].rpartition("@")[2] in ("", "localhost"):
        messages.append(
            Error(
                "DEFAULT_FROM_EMAIL has no real domain: SMTP servers reject such a sender.",
                hint="DEFAULT_FROM_EMAIL=Mieszkownik <noreply@<domain>>",
                id="flatflow.E005",
            )
        )
    if not settings.NUM_PROXIES:
        messages.append(
            Error(
                "NUM_PROXIES is 0: behind the hosting proxy every client has the proxy's IP (one "
                "limit of requests and logins for everybody) and https is not recognised (redirect "
                "loop with SECURE_SSL_REDIRECT, refused POSTs).",
                hint="NUM_PROXIES=1, or 2 behind Cloudflare and the mikr.us proxy: compare the IP "
                "saved in LinkRequest with your own (README, server, step 3)",
                id="flatflow.E007",
            )
        )
    if not crypto.available():
        messages.append(
            Error(
                "FIELD_ENCRYPTION_KEYS is missing or not a Fernet key: users could not save their "
                "WhatsApp data, and saved data could not be sent.",
                hint="FIELD_ENCRYPTION_KEYS=<key from backend/scripts/init_dev_env.py comment>",
                id="flatflow.E008",
            )
        )
    if settings.ALLOW_PUBLIC_SIGNUP:
        messages.append(
            Warning(
                "ALLOW_PUBLIC_SIGNUP is on: anyone can register as an owner (the spec starts "
                "with False).",
                id="flatflow.W001",
            )
        )
    if database_without_tls(settings.DATABASES["default"]):
        messages.append(
            Warning(
                "The database is reached over the network without sslmode=require: psycopg "
                "falls back to plain text when TLS is not offered (password and data in clear).",
                hint="DATABASE_URL=postgres://...?sslmode=require (verify-full with the CA)",
                id="flatflow.W002",
            )
        )
    return messages


LOCAL_HOSTS = ("", "localhost", "127.0.0.1", "::1")


def database_without_tls(database: dict[str, Any]) -> bool:
    """A PostgreSQL server on another machine whose connection may run without TLS (psycopg's
    default ``sslmode=prefer`` silently accepts a plain one)."""
    host = str(database.get("HOST") or "")
    if "postgresql" not in str(database.get("ENGINE", "")) or host in LOCAL_HOSTS:
        return False
    if host.startswith("/"):  # a Unix socket
        return False
    options = database.get("OPTIONS") or {}
    return options.get("sslmode") not in ("require", "verify-ca", "verify-full")
