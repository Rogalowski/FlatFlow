"""Writing to the people who run the service from the app."""

from collections.abc import Callable
from smtplib import SMTPException

import pytest
from django.core import mail
from django.test import Client
from pytest_django import Settings

from apps.accounts.models import User

URL = "/api/contact/"
JSON = "application/json"


def write(client: Client, message: str = "Wykres się nie rysuje") -> tuple[int, str]:
    response = client.post(URL, {"message": message}, content_type=JSON)
    return response.status_code, response.json()["code"] if response.content else ""


def test_a_message_reaches_the_contact_address_and_the_answer_the_user(
    api: Callable[[User], Client], owner: User, settings: Settings
) -> None:
    User.objects.filter(pk=owner.pk).update(display_name="Jacek\nBcc: x@example.com")
    owner.refresh_from_db()
    assert write(api(owner), "  Pomysł: ciemne ikony  ") == (204, "")
    (sent,) = mail.outbox
    assert (sent.to, sent.reply_to) == ([settings.CONTACT_EMAIL], [owner.email])
    assert (sent.cc, sent.bcc) == ([], [])
    assert "\n" not in sent.subject
    assert str(sent.body).startswith("Pomysł: ciemne ikony\n\n--\nJacek Bcc:")


def test_only_who_is_logged_in_writes_and_not_without_end(
    api: Callable[[User], Client], owner: User
) -> None:
    assert write(Client())[0] == 401
    client = api(owner)
    assert write(client, "   ")[0] == 422
    assert write(client, "a" * 5001)[0] == 422
    assert mail.outbox == []
    assert [write(client)[0] for _ in range(4)] == [204, 204, 204, 429]
    assert len(mail.outbox) == 3


def test_a_mail_failure_is_told(
    api: Callable[[User], Client], owner: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object, **kwargs: object) -> int:
        raise SMTPException("down")

    monkeypatch.setattr("django.core.mail.EmailMessage.send", broken)
    assert write(api(owner)) == (503, "mail_failed")
