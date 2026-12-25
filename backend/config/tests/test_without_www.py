"""The site has one address: www leads to the same page without it (G14 of stage 16)."""

import pytest
from django.test import Client
from pytest_django import Settings


@pytest.fixture(autouse=True)
def _site(settings: Settings) -> None:
    settings.SITE_URL = "https://mieszkownik.pl"
    settings.ALLOWED_HOSTS = ["mieszkownik.pl", "www.mieszkownik.pl"]
    settings.SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    settings.SECURE_HSTS_SECONDS = 60


@pytest.mark.parametrize(
    "path", ["/", "/auth/magic?token=a%2Fb&x=1", "/static/og-image.jpg", "/api/config/"]
)
def test_www_leads_to_the_same_page_without_it(client: Client, path: str) -> None:
    for host in ("www.mieszkownik.pl", "WWW.mieszkownik.pl"):
        answer = client.get(path, headers={"host": host, "x-forwarded-proto": "https"})
        assert answer.status_code == 301
        assert answer["Location"] == f"https://mieszkownik.pl{path}"
        assert "max-age=60" in answer["Strict-Transport-Security"]


def test_other_addresses_stay_as_they_are(db: None, client: Client) -> None:
    for host, status in (
        ("mieszkownik.pl", 200),
        ("www.example.com", 400),  # not ours: Django refuses it
        ("wwwxmieszkownik.pl", 400),
    ):
        answer = client.get("/api/config/", headers={"host": host, "x-forwarded-proto": "https"})
        assert answer.status_code == status, host
