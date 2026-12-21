"""What the backend owes the Vue app: its shell on every client route and an up-to-date schema."""

import json
import re
from pathlib import Path

import pytest
from django.test import Client
from pytest_django import Settings

from apps.core.errors import DEFAULT_CODES
from config.management.commands.export_openapi import SCHEMA_PATH, schema_json


def test_every_client_route_gets_the_app_shell(
    client: Client, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest = tmp_path / "manifest.json"
    entry = {"file": "assets/main-abc123.js", "src": "src/main.ts", "isEntry": True}
    manifest.write_text(json.dumps({"src/main.ts": entry}), encoding="utf-8")
    settings.DJANGO_VITE = {"default": {"dev_mode": False, "manifest_path": manifest}}
    # django-vite keeps one loader per process: start from these settings, restore it afterwards
    monkeypatch.setattr("django_vite.core.asset_loader.DjangoViteAssetLoader._instance", None)

    for path in ("/", "/login", "/auth/magic?token=abc", "/apartments/1/billing/2"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert b'<div id="app"></div>' in response.content
        assert b'<html lang="pl">' in response.content
        assert b'src="/static/assets/main-abc123.js"' in response.content
        assert "csrftoken" in response.cookies
    assert client.post("/login").status_code == 405
    assert client.get("/api/auth/me/").status_code == 401  # the API keeps its own answers
    # Not the app: the other prefixes (APPEND_SLASH without the slash) and files in the root
    assert client.get("/admin").status_code == client.get("/api").status_code == 301
    for path in ("/static/app.js", "/media/covers/x.png", "/favicon.ico", "/robots.txt"):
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
