import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from django.core.management import call_command
from playwright.sync_api import Page, expect
from pytest_django import Settings
from pytest_django.live_server_helper import LiveServer

from apps.apartments.models import Apartment

SHEETS = sorted(Path(__file__).resolve().parents[2].glob("NaKrzywka*.xlsx"))
OWNER = "jacek@example.com"
TENANT = "przemek@flatflow.invalid"  # seeded tenants have reserved addresses


@pytest.fixture(scope="session", autouse=True)
def _database_calls_beside_playwright() -> Iterator[None]:
    """Playwright's sync API keeps an asyncio loop in the test thread, so Django refuses database
    calls there (SynchronousOnlyOperation). The test code is synchronous: lift that guard, only
    for the tests in this directory (session scope: before the test database is created)."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        yield


@pytest.fixture
def site(live_server: LiveServer, settings: Settings) -> str:
    """Na Krzywka with January-November 2026 and a bank account (the QR code needs one)."""
    assert SHEETS, "NaKrzywka*.xlsx not found in the repository root"
    call_command("seed_2026", file=SHEETS[0], owner_email=OWNER, verbosity=0)
    Apartment.objects.update(
        bank_account_iban="PL61109010140000071219812874", bank_recipient_name="Jacek"
    )
    settings.SITE_URL = live_server.url  # the links point to the live server
    settings.MAGIC_LINK_IN_RESPONSE = True
    return live_server.url


def log_in(page: Page, site: str, email: str) -> None:
    """Through the login page with the development link; ends on the apartment dashboard."""
    page.goto(f"{site}/login")
    page.get_by_label("Adres e-mail").fill(email)
    page.get_by_role("button", name="Wyślij link do logowania").click()
    expect(page.get_by_text("Jeśli konto istnieje")).to_be_visible()
    page.locator("a[href*='/auth/magic?token=']").click()
    expect(page).to_have_url(re.compile(r"/apartments/\d+/?$"))
