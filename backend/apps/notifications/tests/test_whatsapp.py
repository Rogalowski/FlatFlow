"""WhatsApp through CallMeBot (K4 of stage 7) with a fake API: encryption, test limit, queue."""

import io
import logging
from collections.abc import Callable
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request

import pytest
from cryptography.fernet import Fernet
from django.core.management import call_command
from django.test import Client
from pytest_django import Settings

from apps.accounts.models import User
from apps.core import crypto
from apps.notifications.models import NotificationDelivery, NotificationSettings
from apps.notifications.services import notify
from apps.notifications.tests.test_notifications import BILL

JSON = "application/json"
KEY = "s3cr3t-callmebot"


class FakeCallMeBot:
    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []
        self.answer = b"Message queued. You will receive it in a few seconds."

    def __call__(self, request: Request, timeout: float) -> io.BytesIO:
        url = urlsplit(request.full_url)
        assert (url.scheme, url.netloc, url.path) == ("https", "api.callmebot.com", "/whatsapp.php")
        self.sent.append({k: v[0] for k, v in parse_qs(url.query).items()})
        return io.BytesIO(self.answer)


@pytest.fixture
def callmebot(monkeypatch: pytest.MonkeyPatch) -> FakeCallMeBot:
    fake = FakeCallMeBot()
    monkeypatch.setattr("apps.notifications.whatsapp.urlopen", fake)
    return fake


def test_the_number_and_key_are_stored_encrypted_and_never_returned(
    callmebot: FakeCallMeBot,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
    caplog: pytest.LogCaptureFixture,
) -> None:
    jan = make_user("jan@example.com", "Jan", language="en")
    client = api(jan)
    assert client.get("/api/notifications/settings/").json()["whatsapp_available"] is True
    saved = client.put(
        "/api/notifications/whatsapp/", {"phone": "+48 600 100 200", "apikey": KEY}, JSON
    )
    assert saved.status_code == 200
    body = saved.json()
    assert (body["whatsapp_connected"], body["whatsapp_hint"]) == (True, "200")
    assert KEY not in saved.content.decode() and "600100200" not in saved.content.decode()
    stored = NotificationSettings.objects.get(user=jan).whatsapp_secret
    assert KEY not in stored and "600100200" not in stored
    assert KEY in crypto.decrypt(stored)

    caplog.set_level(logging.DEBUG)
    assert client.post("/api/notifications/whatsapp/test/").status_code == 204
    assert callmebot.sent[0] == {
        "phone": "+48600100200",
        "apikey": KEY,
        "text": "Mieszkownik: a test message. WhatsApp notifications work.",
    }
    for _ in range(2):
        client.post("/api/notifications/whatsapp/test/")
    limited = client.post("/api/notifications/whatsapp/test/")
    assert (limited.status_code, limited.json()["code"]) == (429, "rate_limited")
    assert len(callmebot.sent) == 3

    notify(jan, "BILL_PUBLISHED", BILL)
    call_command("deliver_notifications")
    assert callmebot.sent[-1]["text"].startswith("Bill 01/2026: 459.89 PLN to pay")
    assert NotificationDelivery.objects.get().status == "SENT"
    assert KEY not in caplog.text

    off = client.delete("/api/notifications/whatsapp/").json()
    assert (off["whatsapp_connected"], off["whatsapp_hint"]) == (False, "")


def test_a_refused_key_disconnects_and_keys_rotate(
    callmebot: FakeCallMeBot,
    settings: Settings,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    jan = make_user("jan@example.com", "Jan")
    client = api(jan)
    client.put("/api/notifications/whatsapp/", {"phone": "+48600100200", "apikey": KEY}, JSON)
    # A new key first, the old one after it: old secrets still open, new ones use the new key
    old = settings.FIELD_ENCRYPTION_KEYS[0]
    settings.FIELD_ENCRYPTION_KEYS = [Fernet.generate_key().decode(), old]
    assert KEY in crypto.decrypt(NotificationSettings.objects.get(user=jan).whatsapp_secret)
    settings.FIELD_ENCRYPTION_KEYS = [old]

    callmebot.answer = b"APIKey is invalid. You need to get a new one."
    response = client.post("/api/notifications/whatsapp/test/")
    assert (response.status_code, response.json()["code"]) == (502, "whatsapp_failed")
    notify(jan, "BILL_PUBLISHED", BILL)
    call_command("deliver_notifications")
    assert NotificationDelivery.objects.get().last_error == "whatsapp_bad_key"
    assert NotificationSettings.objects.get(user=jan).whatsapp_secret == ""

    settings.FIELD_ENCRYPTION_KEYS = []
    assert client.get("/api/notifications/settings/").json()["whatsapp_available"] is False
    refused = client.put(
        "/api/notifications/whatsapp/", {"phone": "+48600100200", "apikey": KEY}, JSON
    )
    assert (refused.status_code, refused.json()["code"]) == (503, "encryption_disabled")
    bad = client.put("/api/notifications/whatsapp/", {"phone": "600", "apikey": KEY}, JSON)
    assert bad.status_code == 422
