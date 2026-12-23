"""Mails to the people who run the service: a failed backup, the server log."""

import socket
from typing import Any

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import CommandError
from django.db import OperationalError
from django.template.loader import render_to_string

from apps.accounts.models import User


def mail_superusers(template: str, context: dict[str, Any]) -> int:
    """``ops/<template>.<language>.txt`` (first line = subject) to every active superuser."""
    # Only columns of the first migration: deploy.sh runs ``backup_alert`` with the new code before
    # migrate (a failed backup before the migrations), on the old schema
    try:
        superusers = User.objects.filter(is_superuser=True, is_active=True).exclude(email="")
        recipients = list(superusers.only("email", "display_name", "preferred_language"))
    except OperationalError:  # the database is down: the news must still come
        recipients = [User(email=settings.CONTACT_EMAIL, display_name=settings.APP_NAME)]
    if not recipients:
        raise CommandError("No active superuser with an e-mail address to alert")
    values = {"app_name": settings.APP_NAME, "host": socket.gethostname(), **context}
    for user in recipients:
        text = render_to_string(
            f"ops/{template}.{user.preferred_language}.txt", {**values, "user": user}
        )
        subject, body = text.split("\n", 1)
        send_mail(" ".join(subject.split()), body.strip() + "\n", None, [user.email])
    return len(recipients)
