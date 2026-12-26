"""``smoke_live`` against the app itself: its HTTP requests go through the Django test client
instead of a socket (the agent never starts a server), configured like the server behind the
hosting proxy."""

import json
import re
from email.message import Message
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from pytest_django import Settings

from apps.accounts import turnstile
from config.management.commands import smoke_live
from config.management.commands.smoke_live import Answer

pytestmark = pytest.mark.django_db


def through_django(url: str, headers: dict[str, str]) -> Answer:
    """``fetch`` without a socket; an https URL arrives as through the hosting proxy."""
    parts = urlsplit(url)
    if parts.scheme == "https":
        headers = {"X-Forwarded-Proto": "https", **headers}
    response = Client().get(parts.path, headers=headers)
    message = Message()
    for name, value in response.items():
        message[name] = value
    for cookie in response.cookies.values():
        message["Set-Cookie"] = cookie.OutputString()
    body = response.getvalue()  # also the streamed file of a WhiteNoise answer
    response.close()
    return Answer(response.status_code, message, body)


@pytest.fixture
def build(settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A frontend build in tmp_path, served by WhiteNoise (from the finders instead of
    collectstatic), and the settings of the server behind the proxy."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "assets" / "main-abc123.js").write_text("console.log('flatflow')\n")
    (dist / ".vite").mkdir()
    entry = {"file": "assets/main-abc123.js", "src": "src/main.ts", "isEntry": True}
    public = {
        "file": "assets/public-def456.css",
        "src": "src/styles/public.css",
        "isEntry": True,
    }
    script = {"file": "assets/public-ghi789.js", "src": "src/public.ts", "isEntry": True}
    manifest = {"src/main.ts": entry, "src/styles/public.css": public, "src/public.ts": script}
    (dist / ".vite" / "manifest.json").write_text(json.dumps(manifest))
    settings.STATICFILES_DIRS = [dist]
    settings.WHITENOISE_USE_FINDERS = True
    settings.DJANGO_VITE = {
        "default": {"dev_mode": False, "manifest_path": dist / ".vite" / "manifest.json"}
    }
    monkeypatch.setattr("django_vite.core.asset_loader.DjangoViteAssetLoader._instance", None)
    settings.SITE_URL = "https://testserver"
    settings.SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    settings.SECURE_SSL_REDIRECT = True
    monkeypatch.setattr(smoke_live, "fetch", through_django)
    return dist


def run(capsys: pytest.CaptureFixture[str], *args: str) -> list[str]:
    try:
        call_command("smoke_live", "--base-url", "http://127.0.0.1:8000", *args)
    finally:
        lines = capsys.readouterr().out.splitlines()
    return lines


def test_a_healthy_service_passes_every_check(
    build: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = run(capsys, "--probes")
    assert [re.sub(r" \(.*\)$", "", line) for line in lines] == [
        "ok   database",
        "ok   page",
        "ok   script",
        "ok   home",
        "ok   api",
        "ok   admin static",
        "ok   https redirect",
        "ok   smtp",
        "ok   captcha",
        "ok   public https",
    ]
    assert "ok   page (/static/assets/main-abc123.js)" in lines
    assert "ok   home (/static/assets/public-def456.css)" in lines


def test_a_missing_script_fails_its_check_and_the_command(
    build: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (build / "assets" / "main-abc123.js").unlink()
    with pytest.raises(CommandError, match=r"Smoke test failed: script$"):
        call_command("smoke_live", "--base-url", "http://127.0.0.1:8000")
    out = capsys.readouterr().out
    assert "FAIL script: HTTP 404, expected 200" in out
    assert "ok   api" in out  # the other checks still ran


def test_a_csrf_cookie_without_secure_fails(
    build: Path, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    settings.CSRF_COOKIE_SECURE = False
    with pytest.raises(CommandError, match=r"Smoke test failed: api$"):
        call_command("smoke_live", "--base-url", "http://127.0.0.1:8000")
    assert "FAIL api: the CSRF cookie is not Secure" in capsys.readouterr().out


def test_a_host_refused_by_django_is_named_as_such(
    build: Path, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    settings.ALLOWED_HOSTS = ["mieszkownik.pl"]  # the proxy sent another Host
    with pytest.raises(CommandError, match=r"public https"):
        call_command("smoke_live", "--base-url", "http://127.0.0.1:8000", "--probes")
    assert "FAIL public https: HTTP 400: Django refused the Host" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("codes", "result"),
    [
        ({"invalid-input-response"}, None),
        ({"invalid-input-secret"}, "Cloudflare says invalid-input-secret"),
        ({"no-answer"}, "Cloudflare says no-answer"),
        (set(), "Cloudflare says yes to a made-up token (a test key?)"),
    ],
)
def test_the_secret_of_turnstile_is_tried_with_a_made_up_token(
    build: Path,
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    codes: set[str],
    result: str | None,
) -> None:
    settings.TURNSTILE_SITE_KEY = settings.TURNSTILE_SECRET_KEY = "x"
    monkeypatch.setattr(turnstile, "problems", lambda token: codes)
    if result is None:
        assert "ok   captcha" in run(capsys, "--probes")
        return
    with pytest.raises(CommandError, match=r"Smoke test failed: captcha$"):
        call_command("smoke_live", "--base-url", "http://127.0.0.1:8000", "--probes")
    assert result in capsys.readouterr().out


def test_the_redirect_check_is_skipped_without_ssl_redirect(
    build: Path, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    settings.SECURE_SSL_REDIRECT = False
    assert "ok   https redirect (skipped: SECURE_SSL_REDIRECT=False)" in run(capsys)


def test_wait_retries_until_gunicorn_opens_the_port(
    build: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    refused = iter([True, True])

    def starting(url: str, headers: dict[str, str]) -> Answer:
        if next(refused, False):
            raise ConnectionRefusedError
        return through_django(url, headers)

    monkeypatch.setattr(smoke_live, "fetch", starting)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    assert "ok   page (/static/assets/main-abc123.js)" in run(capsys, "--wait", "30")
