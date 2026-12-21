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
    if parseaddr(settings.DEFAULT_FROM_EMAIL)[1].rpartition("@")[2] in ("", "localhost"):
        messages.append(
            Error(
                "DEFAULT_FROM_EMAIL has no real domain: SMTP servers reject such a sender.",
                hint="DEFAULT_FROM_EMAIL=FlatFlow <noreply@<domain>>",
                id="flatflow.E005",
            )
        )
    if not settings.NUM_PROXIES:
        messages.append(
            Error(
                "NUM_PROXIES is 0: behind the hosting proxy every client has the proxy's IP (one "
                "login rate limit for everybody) and https is not recognised (redirect loop with "
                "SECURE_SSL_REDIRECT, refused POSTs).",
                hint="NUM_PROXIES=1",
                id="flatflow.E007",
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
    return messages
