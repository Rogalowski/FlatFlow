"""A message to the people who run the service: a problem, an idea, a question."""

import logging
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import EmailMessage

from apps.accounts.models import User
from apps.accounts.services import check_rate_limit, refuse_demo
from apps.core.errors import ApiError

logger = logging.getLogger(__name__)


def write_to_us(user: User, message: str, ip: str) -> None:
    """Mail ``message`` to ``CONTACT_EMAIL``; the answer goes to the user's address. As many in a
    window as login links."""
    refuse_demo(user)
    check_rate_limit(f"contact:{user.pk}", ip)
    name = " ".join(f"{user.display_name} {user.last_name}".split())  # one line: a mail header
    mail = EmailMessage(
        f"{settings.APP_NAME}, kontakt: {name}",
        f"{message}\n\n--\n{name}, {user.email}\n",
        None,
        [settings.CONTACT_EMAIL],
        reply_to=[user.email],
    )
    try:
        mail.send()
    except (SMTPException, OSError) as exc:
        logger.exception("Contact message of user %s failed", user.pk)
        raise ApiError(503, "mail_failed", "The message could not be sent") from exc
