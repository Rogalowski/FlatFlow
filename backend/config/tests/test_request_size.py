"""A body too large is refused before anything reads it (S5 of docs/SECURITY_AUDIT.md)."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpRequest
from django.test import Client
from pytest_django import Settings

MARGIN = 1024 * 1024  # what the form around the photo may add


def test_a_body_too_large_is_refused_before_it_is_read(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a login, but with a made-up CSRF cookie: the CSRF check would parse the form, and
    with it write the whole file to the disk, before anybody asks who sends it."""
    settings.COVER_IMAGE_MAX_BYTES = 10
    parsed: list[str] = []
    original = HttpRequest.parse_file_upload

    def spy(self: HttpRequest, *args: object) -> object:
        parsed.append(self.path)
        return original(self, *args)  # type: ignore[arg-type]

    monkeypatch.setattr(HttpRequest, "parse_file_upload", spy)
    client = Client(enforce_csrf_checks=True)
    client.cookies["csrftoken"] = "a" * 32

    def send(path: str, size: int) -> int:
        photo = SimpleUploadedFile("x.png", b"0" * size)
        return client.post(path, {"csrfmiddlewaretoken": "a" * 32, "file": photo}).status_code

    for path in ("/api/apartments/1/cover/", "/api/auth/request-link/", "/", "/admin/"):
        assert send(path, MARGIN + 10) == 413, path
    assert parsed == []
    assert send("/api/apartments/1/cover/", 10) == 401  # a normal one: read, then no session
    assert parsed == ["/api/apartments/1/cover/"]


def test_the_refusal_looks_like_any_api_error(client: Client) -> None:
    response = client.post(
        "/api/apartments/1/cover/", b"", content_type="image/png", CONTENT_LENGTH=str(10**12)
    )
    assert (response.status_code, response.json()["code"]) == (413, "image_too_large")
    assert response["X-Content-Type-Options"] == "nosniff"
    assert "Permissions-Policy" in response
