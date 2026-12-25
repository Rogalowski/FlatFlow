"""Cloudflare Turnstile on the sign-up form (G10 of stage 16): whom it lets through, and what a bot
without a token cannot use up."""

import json
from collections.abc import Callable
from io import BytesIO
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl
from urllib.request import Request

import pytest
from django.core import mail
from django.test import Client
from pytest_django import Settings

from apps.accounts.models import LinkRequest, User
from apps.accounts.services import SIGNUPS_PER_WINDOW, sha256

SECRET = "pytest-only-turnstile-secret"


class FakeCloudflare:
    """The ``urlopen`` of ``turnstile.py``: ``good`` tokens work once."""

    def __init__(self) -> None:
        self.good = {"good-token"}
        self.failure: Exception | None = None
        self.answer: bytes | None = None
        self.asked = 0

    def __call__(self, request: Request, timeout: float) -> BytesIO:
        self.asked += 1
        if self.failure:
            raise self.failure
        assert request.full_url == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
        assert isinstance(request.data, bytes)
        form = dict(parse_qsl(request.data.decode()))
        assert form.keys() == {"secret", "response"}  # not the address of the visitor
        if form["secret"] != SECRET:
            wrong = BytesIO(b'{"success": false, "error-codes": ["invalid-input-secret"]}')
            raise HTTPError(request.full_url, 400, "Bad Request", request.headers, wrong)  # type: ignore[arg-type]
        if self.answer is not None:
            return BytesIO(self.answer)
        good = form["response"] in self.good
        self.good.discard(form["response"])
        codes = [] if good else ["invalid-input-response"]
        return BytesIO(json.dumps({"success": good, "error-codes": codes}).encode())


@pytest.fixture
def cloudflare(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> FakeCloudflare:
    settings.ALLOW_PUBLIC_SIGNUP = True
    settings.TURNSTILE_SITE_KEY, settings.TURNSTILE_SECRET_KEY = "site-key", SECRET
    fake = FakeCloudflare()
    monkeypatch.setattr("apps.accounts.turnstile.urlopen", fake)
    return fake


def sign_up(email: str = "ola@example.com", ip: str = "203.0.113.7", **fields: str) -> Any:
    body = {"email": email, "display_name": "Ola"} | fields
    return Client(REMOTE_ADDR=ip).post("/api/auth/signup/", body, "application/json")


@pytest.mark.usefixtures("db")
def test_a_good_token_makes_one_account(cloudflare: FakeCloudflare) -> None:
    assert sign_up(captcha="good-token").status_code == 204
    assert User.objects.get().email == "ola@example.com"
    assert len(mail.outbox) == 1
    again = sign_up("jan@example.com", captcha="good-token")
    assert (again.status_code, again.json()["code"]) == (400, "captcha_failed")
    assert User.objects.count() == 1


@pytest.mark.usefixtures("db")
def test_bots_do_not_use_up_the_limit_of_the_server(
    cloudflare: FakeCloudflare, caplog: pytest.LogCaptureFixture
) -> None:
    for i in range(SIGNUPS_PER_WINDOW + 5):
        token = {"captcha": "made-up"} if i % 2 else {}
        assert sign_up(f"bot{i}@example.com", f"203.0.113.{i}", **token).status_code == 400
    assert not User.objects.exists()
    assert not LinkRequest.objects.filter(email_hash=sha256("signup")).exists()
    assert cloudflare.asked == (SIGNUPS_PER_WINDOW + 5) // 2  # nothing to ask without a token
    assert "Security: captcha refused (invalid-input-response)" in caplog.messages
    assert "Security: captcha refused (missing-input-response)" in caplog.messages
    assert sign_up(ip="198.51.100.1", captcha="good-token").status_code == 204


@pytest.mark.usefixtures("db")
def test_one_address_cannot_keep_asking_cloudflare(
    cloudflare: FakeCloudflare, settings: Settings
) -> None:
    found = [sign_up(f"bot{i}@example.com", captcha="x").status_code for i in range(15)]
    allowed = settings.MAGIC_LINK_RATE_PER_IP
    assert found == [400] * allowed + [429] * (15 - allowed)
    assert cloudflare.asked == allowed


@pytest.mark.usefixtures("db")
@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"failure": URLError("no route")}, "no-answer"),
        ({"failure": TimeoutError()}, "no-answer"),
        ({"answer": b"<html>"}, "bad-answer"),
        ({"answer": b"[]"}, "bad-answer"),
        ({"answer": b'{"success": "yes"}'}, "bad-answer"),
        ({"answer": b'{"success": false, "error-codes": []}'}, "no-reason"),
        ({"answer": b'{"success": false, "error-codes": ["internal-error"]}'}, "internal-error"),
        ({"secret": "another"}, "invalid-input-secret"),
    ],
)
def test_without_an_answer_nobody_signs_up_and_the_log_says_why(
    cloudflare: FakeCloudflare,
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
    change: dict[str, Any],
    reason: str,
) -> None:
    settings.TURNSTILE_SECRET_KEY = change.pop("secret", SECRET)
    vars(cloudflare).update(change)
    response = sign_up(captcha="good-token")
    assert (response.status_code, response.json()["code"]) == (400, "captcha_failed")
    assert f"Security: captcha not checked ({reason})" in caplog.messages
    assert not User.objects.exists()


@pytest.mark.usefixtures("db")
def test_only_the_sign_up_form_asks(
    cloudflare: FakeCloudflare, settings: Settings, make_user: Callable[..., User]
) -> None:
    make_user("jan@example.com")
    link = Client().post(
        "/api/auth/request-link/", {"email": "jan@example.com"}, "application/json"
    )
    assert (link.status_code, len(mail.outbox)) == (204, 1)
    settings.ALLOW_PUBLIC_SIGNUP = False
    assert sign_up(captcha="good-token").json()["code"] == "signup_disabled"
    assert cloudflare.asked == 0


@pytest.mark.usefixtures("db")
@pytest.mark.parametrize("missing", ["TURNSTILE_SITE_KEY", "TURNSTILE_SECRET_KEY"])
def test_without_both_keys_there_is_no_check(
    cloudflare: FakeCloudflare, settings: Settings, missing: str
) -> None:
    assert Client().get("/api/config/").json()["turnstile_site_key"] == "site-key"
    setattr(settings, missing, "")
    assert Client().get("/api/config/").json()["turnstile_site_key"] == ""
    assert sign_up().status_code == 204
    assert cloudflare.asked == 0
