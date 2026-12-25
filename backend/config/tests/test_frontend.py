"""What the backend owes the Vue app: its shell on every client route and an up-to-date schema."""

import json
import re
from collections.abc import Callable
from pathlib import Path

from django.test import Client
from pytest_django import Settings

from apps.accounts.models import User
from apps.core.errors import DEFAULT_CODES
from config.management.commands.export_openapi import SCHEMA_PATH, schema_json


def test_every_client_route_gets_the_app_shell(
    client: Client, vite_build: Path, make_user: Callable[..., User]
) -> None:
    for path in (
        "/login",
        "/install",
        "/auth/magic?token=abc",
        "/apartments/1/billing/2",
        "/notifications",
        "/user-stats",
        "/auth/delete?token=abc",
    ):
        response = client.get(path)
        assert response.status_code == 200, path
        assert b'<div id="app"></div>' in response.content
        assert b'<html lang="pl">' in response.content
        assert b'src="/static/assets/main-abc123.js"' in response.content
        assert "csrftoken" in response.cookies
        # The app is not for search engines (B7 of stage 9)
        assert response["X-Robots-Tag"] == "noindex"
        assert b'<meta name="robots" content="noindex">' in response.content
        assert b'href="/static/favicon.svg?v=6"' in response.content
    assert client.post("/login").status_code == 405
    assert client.get("/api/auth/me/").status_code == 401  # the API keeps its own answers
    # "/" is the public home page for a guest and the app for a logged-in user (stage 9)
    assert b'<div id="app">' not in client.get("/").content
    client.force_login(make_user("ola@example.com", "Ola", language="en"))
    home = client.get("/")
    assert b'<div id="app"></div>' in home.content
    assert b'<html lang="en">' in home.content
    client.logout()
    # Not the app: the other prefixes (APPEND_SLASH without the slash) and files in the root
    assert client.get("/admin").status_code == client.get("/api").status_code == 301
    for path in (
        "/static/app.js",
        "/media/covers/x.png",
        "/apple-touch-icon.png",
        "/.env",
        "/.git/config",
        "/backend/.env",
        "/backup/db.sql",
        "/wp-admin/setup.php",
    ):
        response = client.get(path)
        assert response.status_code == 404, path
        assert b'<div id="app">' not in response.content, path


def test_the_frontend_has_the_current_api_schema() -> None:
    assert SCHEMA_PATH.read_text(encoding="utf-8") == schema_json(), (
        "The API schemas changed: run `manage.py export_openapi`, then `pnpm api:types`"
    )


def test_every_api_error_code_is_translated(settings: Settings) -> None:
    """Product rule 6: errors carry a stable code that the frontend translates."""
    raised = re.compile(r'ApiError\(\s*\d+,\s*"([a-z_]+)"')
    codes = {"csrf_failed", "validation_error", "error", *DEFAULT_CODES.values()}
    for source in settings.BASE_DIR.glob("*/**/*.py"):
        if "tests" not in source.parts and ".venv" not in source.parts:
            codes |= set(raised.findall(source.read_text(encoding="utf-8")))
    for language in ("pl", "en"):
        file = settings.FRONTEND_DIR / "src" / "i18n" / f"{language}.json"
        translated = json.loads(file.read_text(encoding="utf-8"))["errors"].keys()
        assert sorted(codes - translated) == [], language
