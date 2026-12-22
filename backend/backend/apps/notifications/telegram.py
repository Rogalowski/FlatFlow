"""Telegram Bot API over ``urllib`` (no new dependency): ``send`` a message, read ``updates``.

The token lives only in ``TELEGRAM_BOT_TOKEN``; it is part of every URL, so neither the URL nor
the original exception is ever logged or stored: errors carry a short code only (K3 of stage 7).
Any of the calls is easy to adjust if the API changes (K0).
"""

import json
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings

TIMEOUT = 10  # seconds; the timer runs every minute


class DeliveryError(Exception):
    """A failed call: ``code`` for the log and the delivery row; ``permanent`` = do not retry
    (the user blocked the bot, the chat is gone)."""

    def __init__(self, code: str, permanent: bool = False) -> None:
        super().__init__(code)
        self.code = code
        self.permanent = permanent


def enabled() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_BOT_NAME)


def _call(method: str, payload: dict[str, Any]) -> Any:
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    request = Request(  # nosec B310 - a fixed https URL
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310  # nosec B310
            body = json.loads(response.read().decode())
    except HTTPError as exc:
        # 400 chat not found / 403 bot blocked: retrying will not help
        raise DeliveryError(f"telegram_{exc.code}", permanent=exc.code in (400, 403)) from None
    except URLError, OSError, HTTPException, ValueError:
        raise DeliveryError("telegram_network") from None
    if not isinstance(body, dict):
        raise DeliveryError("telegram_bad_answer")
    if not body.get("ok"):
        code = int(body.get("error_code") or 0)
        raise DeliveryError(f"telegram_{code}", permanent=code in (400, 403))
    return body.get("result")


def send(chat_id: str, text: str) -> None:
    _call(
        "sendMessage", {"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True}
    )


def updates(offset: int | None) -> list[dict[str, Any]]:
    """New messages to the bot; asking with ``offset`` = last ``update_id`` + 1 confirms the
    earlier ones (Telegram then forgets them)."""
    payload: dict[str, Any] = {"timeout": 0, "allowed_updates": ["message"]}
    if offset is not None:
        payload["offset"] = offset
    result: list[dict[str, Any]] = _call("getUpdates", payload) or []
    return result


def link(code: str) -> str:
    return f"https://t.me/{settings.TELEGRAM_BOT_NAME}?start={code}"
