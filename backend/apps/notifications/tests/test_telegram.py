"""Telegram (K2, K3 of stage 7) with a fake Bot API: linking, the queue, retries, privacy."""

import io
import json
import logging
from collections.abc import Callable
from datetime import timedelta
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from pytest_django import Settings

from apps.accounts.models import User
from apps.notifications.models import NotificationDelivery, NotificationSettings
from apps.notifications.services import notify
from apps.notifications.tests.test_notifications import BILL

JSON = "application/json"
TOKEN = "123456:SECRET-token"


class FakeBot:
    """Answers like the Bot API; ``fail`` makes the next calls raise."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.inbox: list[dict[str, Any]] = []
        self.fail: Exception | None = None

    def __call__(self, request: Request, timeout: float) -> io.BytesIO:
        assert request.full_url.startswith(f"https://api.telegram.org/bot{TOKEN}/")
        if self.fail is not None:
            raise self.fail
        method = request.full_url.rsplit("/", 1)[1]
        payload = json.loads(request.data or b"{}")  # type: ignore[arg-type]
        if method == "sendMessage":
            self.sent.append(payload)
            result: Any = {"message_id": len(self.sent)}
        else:  # getUpdates: what is newer than the offset
            offset = payload.get("offset", 0)
            result = [u for u in self.inbox if u["update_id"] >= offset]
        return io.BytesIO(json.dumps({"ok": True, "result": result}).encode())


@pytest.fixture
def bot(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> FakeBot:
    settings.TELEGRAM_BOT_TOKEN = TOKEN
    settings.TELEGRAM_BOT_NAME = "FlatFlowBot"
    fake = FakeBot()
    monkeypatch.setattr("apps.notifications.telegram.urlopen", fake)
    return fake


def connect(client: Client, bot: FakeBot, chat: int) -> str:
    url: str = client.post("/api/notifications/telegram/link/").json()["url"]
    assert url.startswith("https://t.me/FlatFlowBot?start=")
    code = url.split("start=")[1]
    bot.inbox.append(
        {
            "update_id": 10 + chat,
            "message": {"text": f"/start {code}", "chat": {"id": chat, "type": "private"}},
        }
    )
    return code


def test_the_bot_link_connects_the_chat_and_important_notices_follow(
    bot: FakeBot, make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    jan = make_user("jan@example.com", "Jan")
    client = api(jan)
    assert client.get("/api/notifications/settings/").json()["telegram_available"] is True
    code = connect(client, bot, 777)
    state = client.post("/api/notifications/telegram/check/").json()
    assert state["telegram_connected"] is True
    assert bot.sent[0]["chat_id"] == "777"
    assert bot.sent[0]["text"].startswith("Połączono z aplikacją Mieszkownik")

    # The same code once more (another chat): nothing, it was used
    bot.inbox.append({"update_id": 99, "message": {"text": f"/start {code}", "chat": {"id": 5}}})
    call_command("deliver_notifications")
    assert NotificationSettings.objects.get(user=jan).telegram_chat_id == "777"

    notify(jan, "BILL_PUBLISHED", BILL, action_url="/apartments/1/billing/2")
    notify(jan, "EXPENSE_ADDED", {"description": "x", "payer": "A", "amount": 1, "next_name": "B"})
    assert NotificationDelivery.objects.count() == 1  # only the important one
    call_command("deliver_notifications")
    message = bot.sent[-1]
    assert (message["chat_id"], message["text"].splitlines()[0]) == (
        "777",
        "Rozliczenie 01/2026: 459,89 zł do zapłaty",
    )
    assert message["text"].endswith("http://testserver/apartments/1/billing/2")
    assert NotificationDelivery.objects.get().status == "SENT"

    # A category off for Telegram: no delivery; disconnecting stops it too
    client.patch("/api/notifications/settings/", {"telegram_categories": ["CLEANING"]}, JSON)
    notify(jan, "BILL_PUBLISHED", BILL)
    assert NotificationDelivery.objects.count() == 1
    assert client.delete("/api/notifications/telegram/").json()["telegram_connected"] is False


def test_a_failed_delivery_waits_1_5_30_minutes_then_gives_up_without_the_token_in_logs(
    bot: FakeBot,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
    caplog: pytest.LogCaptureFixture,
) -> None:
    jan = make_user("jan@example.com", "Jan")
    NotificationSettings.objects.create(user=jan, telegram_chat_id="777")
    notify(jan, "BILL_PUBLISHED", BILL)
    delivery = NotificationDelivery.objects.get()
    bot.fail = URLError("down")
    now = timezone.now()
    caplog.set_level(logging.DEBUG)
    for minutes in (1, 5, 30):
        call_command(
            "deliver_notifications", now=timezone.localtime(now).replace(tzinfo=None).isoformat()
        )
        delivery.refresh_from_db()
        assert delivery.status == "PENDING"
        assert delivery.next_attempt_at == now + timedelta(minutes=minutes)
        assert delivery.last_error == "telegram_network"
        now = delivery.next_attempt_at
    call_command(
        "deliver_notifications", now=timezone.localtime(now).replace(tzinfo=None).isoformat()
    )
    delivery.refresh_from_db()
    assert (delivery.status, delivery.attempts) == ("FAILED", 4)
    assert TOKEN not in caplog.text


def test_a_blocked_bot_disconnects_and_no_token_means_no_channel(
    bot: FakeBot,
    settings: Settings,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    jan = make_user("jan@example.com", "Jan")
    NotificationSettings.objects.create(user=jan, telegram_chat_id="777")
    notify(jan, "BILL_PUBLISHED", BILL)
    bot.fail = HTTPError("https://api.telegram.org/x", 403, "Forbidden", {}, io.BytesIO(b"{}"))  # type: ignore[arg-type]
    call_command("deliver_notifications")
    assert NotificationDelivery.objects.get().status == "FAILED"
    assert NotificationSettings.objects.get(user=jan).telegram_chat_id == ""

    settings.TELEGRAM_BOT_TOKEN = ""
    client = api(jan)
    assert client.get("/api/notifications/settings/").json()["telegram_available"] is False
    response = client.post("/api/notifications/telegram/link/")
    assert (response.status_code, response.json()["code"]) == (503, "telegram_disabled")


def test_check_reads_only_for_a_waiting_code_and_a_bot_failure_is_503(
    bot: FakeBot, make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    jan = make_user("jan@example.com", "Jan")
    client = api(jan)
    bot.fail = URLError("down")
    # No code asked for: nothing of his to read, the bot is not called
    assert client.post("/api/notifications/telegram/check/").status_code == 200
    bot.fail = None
    connect(client, bot, 777)
    bot.fail = URLError("down")
    failed = client.post("/api/notifications/telegram/check/")
    assert (failed.status_code, failed.json()["code"]) == (503, "telegram_unavailable")

    # A group chat with a valid code is ignored: only a private chat gets the notices
    bot.fail = None
    code = connect(client, bot, 888)
    bot.inbox = [
        {
            "update_id": 50,
            "message": {"text": f"/start {code}", "chat": {"id": -100, "type": "group"}},
        }
    ]
    assert client.post("/api/notifications/telegram/check/").json()["telegram_connected"] is False


def test_checking_a_waiting_code_is_rate_limited(
    bot: FakeBot,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Stage 9 review (S20): each check with a waiting code waits for the Bot API, so 3 per 10
    minutes, counted before the call; a check without a code reads nothing and is not counted."""
    client = api(make_user("jan@example.com", "Jan"))
    for _ in range(3):
        assert client.post("/api/notifications/telegram/check/").status_code == 200
    client.post("/api/notifications/telegram/link/")  # a code, but no /start in the bot yet
    for _ in range(3):
        assert client.post("/api/notifications/telegram/check/").status_code == 200
    bot.fail = URLError("the limit must answer before the Bot API is called")
    limited = client.post("/api/notifications/telegram/check/")
    assert (limited.status_code, limited.json()["code"]) == (429, "rate_limited")
    assert "Security: rate limit (telegram) hit by" in caplog.text


def test_an_unexpected_error_is_a_retried_attempt_and_a_missing_token_is_not_permanent(
    bot: FakeBot, settings: Settings, make_user: Callable[..., User]
) -> None:
    jan = make_user("jan@example.com", "Jan")
    NotificationSettings.objects.create(user=jan, telegram_chat_id="777")
    notify(jan, "BILL_PUBLISHED", BILL)
    bot.fail = RuntimeError(f"boom {TOKEN}")
    call_command("deliver_notifications")
    delivery = NotificationDelivery.objects.get()
    assert (delivery.status, delivery.attempts) == ("PENDING", 1)
    assert delivery.last_error == "error_RuntimeError"

    settings.TELEGRAM_BOT_TOKEN = ""  # the server lost its configuration: keep the chat
    later = timezone.localtime(delivery.next_attempt_at).replace(tzinfo=None).isoformat()
    call_command("deliver_notifications", now=later)
    delivery.refresh_from_db()
    assert (delivery.status, delivery.last_error) == ("PENDING", "telegram_disabled")
    assert NotificationSettings.objects.get(user=jan).telegram_chat_id == "777"
