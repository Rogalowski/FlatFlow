"""Security headers (B2, B11 of stage 9): CSP with the nonce of the page's scripts on every kind
of response (app shell, public pages, API, admin), Permissions-Policy, the Django defaults."""

import re
from collections.abc import Callable
from pathlib import Path

from django.test import Client

from apps.accounts.models import User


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
