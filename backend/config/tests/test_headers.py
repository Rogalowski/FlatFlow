"""Security headers (B2, B11 of stage 9): CSP with the nonce of the page's scripts on every kind
of response (app shell, public pages, API, admin), Permissions-Policy, the Django defaults."""

import re
import runpy
from collections.abc import Callable
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client

from apps.accounts.models import User
from config.test_profile import TEST_ENV


def policy(header: str) -> dict[str, list[str]]:
    """``"default-src 'self'; ..."`` as {directive: sources}."""
    found = {}
    for part in header.split(";"):
        name, *sources = part.split()
        found[name] = sources
    return found


def test_the_pages_carry_a_nonce_their_scripts_and_styles_use(
    db: None, client: Client, vite_build: Path
) -> None:
    for path in ("/login", "/", "/prywatnosc"):
        response = client.get(path)
        csp = policy(response["Content-Security-Policy"])
        nonce = next(s for s in csp["script-src"] if s.startswith("'nonce-"))
        assert csp["style-src"] == ["'self'", nonce], path
        value = nonce.removeprefix("'nonce-").removesuffix("'")
        page = response.content.decode()
        tags = re.findall(r"<(?:script|link)[^>]*(?:assets/)[^>]*>", page)
        assert tags, path
        assert all(f'nonce="{value}"' in tag for tag in tags), (path, tags)
        assert f'<meta property="csp-nonce" nonce="{value}">' in page
        assert "'unsafe-inline'" not in response["Content-Security-Policy"]
    # A new nonce for every response
    first, second = (client.get("/login")["Content-Security-Policy"] for _ in range(2))
    assert first != second


def test_only_cloudflare_may_put_a_frame_on_a_page_and_only_with_its_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Turnstile (G10 of stage 16): its script comes with our nonce, so no foreign host may give
    the page scripts."""
    for key, frames in (("", []), ("0x4AAA", ["https://challenges.cloudflare.com"])):
        monkeypatch.setitem(TEST_ENV, "TURNSTILE_SITE_KEY", key)
        monkeypatch.setenv("TURNSTILE_SITE_KEY", key)
        csp = runpy.run_path(str(settings.BASE_DIR / "config" / "settings.py"))["SECURE_CSP"]
        assert csp["frame-src"] == ["'self'", *frames]
        assert "cloudflare" not in str(csp["script-src"])


@pytest.mark.parametrize(
    ("debug", "site", "hosts"),
    [
        ("False", "site-id", ["https://gateway.umami.is"]),
        ("False", "", []),
        ("True", "site-id", []),
    ],
)
def test_the_browser_may_talk_to_umami_only_when_it_counts_visits(
    monkeypatch: pytest.MonkeyPatch, debug: str, site: str, hosts: list[str]
) -> None:
    for key, value in {"DEBUG": debug, "UMAMI_WEBSITE_ID": site}.items():
        monkeypatch.setitem(TEST_ENV, key, value)
        monkeypatch.setenv(key, value)
    found = runpy.run_path(str(settings.BASE_DIR / "config" / "settings.py"))
    csp = found["SECURE_CSP"]
    assert [host for host in csp["connect-src"] if "umami" in host] == hosts
    assert bool(found["UMAMI_WEBSITE_ID"]) is bool(hosts)
    assert "umami" not in str(csp["script-src"])


def test_every_response_has_the_policy_and_the_other_headers(
    db: None, client: Client, make_user: Callable[..., User]
) -> None:
    api = client.get("/api/config/")
    csp = policy(api["Content-Security-Policy"])
    assert csp["default-src"] == ["'self'"]
    assert csp["frame-ancestors"] == ["'none'"]
    assert csp["object-src"] == ["'none'"]
    assert (csp["base-uri"], csp["form-action"]) == (["'self'"], ["'self'"])
    assert api["Permissions-Policy"] == (
        "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    )
    assert api["X-Content-Type-Options"] == "nosniff"
    assert api["X-Frame-Options"] == "DENY"
    assert api["Referrer-Policy"] == "same-origin"
    assert api["Cross-Origin-Opener-Policy"] == "same-origin"

    staff = make_user("admin@example.com", "Admin", is_staff=True, is_superuser=True)
    # No password login in the admin: its form leads to the Magic Link (B5)
    login = client.get("/admin/login/?next=/admin/")
    assert (login.status_code, login["Location"]) == (302, "/login")
    client.force_login(staff)
    admin = client.get("/admin/")
    assert admin.status_code == 200
    assert "script-src 'self'" in admin["Content-Security-Policy"]
