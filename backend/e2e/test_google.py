"""Logging in with Google (stage 16) through the built pages: the button, the way there and back,
an account that exists and a new one. Google itself is played by the test."""

import re

import pytest
from playwright.sync_api import Browser, Page, Route, expect
from pytest_django import Settings

from apps.accounts.models import User
from apps.accounts.tests.test_google import CLIENT_ID, SECRET, FakeGoogle
from e2e.conftest import OWNER

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch, settings: Settings, site: str) -> FakeGoogle:
    settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET = CLIENT_ID, SECRET
    settings.ALLOW_PUBLIC_SIGNUP = True
    fake = FakeGoogle()
    monkeypatch.setattr("apps.accounts.google.urlopen", fake)
    return fake


def pick(page: Page, google: FakeGoogle, site: str, email: str, **claims: str) -> None:
    """Whoever comes to Google's page picks the account ``email`` and is sent back."""

    def send_back(route: Route) -> None:
        back = google.agree(route.request.url, email, **claims)
        address = f"{site}/auth/google?state={back['state']}&code={back['code']}&scope=email"
        route.fulfill(status=302, headers={"Location": address})

    page.route("https://accounts.google.com/**", send_back)


def test_google_logs_in_and_makes_an_account(
    google: FakeGoogle, site: str, page: Page, browser: Browser
) -> None:
    pick(page, google, site, OWNER, hd="example.com")
    page.goto(f"{site}/login")
    page.get_by_role("button", name="Kontynuuj z Google").click()
    expect(page).to_have_url(re.compile(r"/apartments/\d+/?$"))

    guest = browser.new_context(locale="pl-PL").new_page()
    pick(guest, google, site, "ola@gmail.com")
    guest.goto(f"{site}/signup")
    guest.get_by_role("button", name="Kontynuuj z Google").click()
    expect(guest.get_by_text("Nie ma jeszcze konta z adresem ola@gmail.com.")).to_be_visible()
    assert not User.objects.filter(email="ola@gmail.com").exists()
    guest.get_by_label("Imię lub nazwa").fill("Ola")
    guest.get_by_role("button", name="Załóż konto").click()
    expect(guest).to_have_url(f"{site}/")
    assert User.objects.get(email="ola@gmail.com").display_name == "Ola"
    guest.context.close()


def test_an_address_google_does_not_vouch_for_goes_to_the_mail(
    google: FakeGoogle, site: str, page: Page
) -> None:
    pick(page, google, site, "jan@wp.pl")
    page.goto(f"{site}/login")
    page.get_by_role("button", name="Kontynuuj z Google").click()
    expect(page.get_by_role("alert")).to_contain_text("Z innym adresem użyj linku")
    page.get_by_role("link", name="Zaloguj się").click()
    expect(page.get_by_label("Adres e-mail")).to_be_visible()
