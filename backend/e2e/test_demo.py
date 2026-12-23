"""The acceptance test of stage 14 in a browser: from the home page to an own copy of the example
apartments without an e-mail, a change in it, and its end, after which nothing is left."""

import re

import pytest
from playwright.sync_api import Browser, Page, expect
from pytest_django import Settings
from pytest_django.live_server_helper import LiveServer

from apps.accounts.models import User
from apps.apartments.models import Apartment
from apps.demo.models import DemoCopy
from apps.expenses.models import SharedExpense

COPY_MS = 20_000  # making a copy takes seconds on a busy computer
pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_a_visitor_tries_the_demo_and_ends_it(
    live_server: LiveServer, settings: Settings, browser: Browser, page: Page
) -> None:
    settings.ALLOW_DEMO = True
    page.goto(live_server.url)
    page.get_by_role("link", name="Wypróbuj demo").first.click()
    page.get_by_role("button", name="Rozpocznij demo").click()
    banner = page.get_by_role("complementary", name="Wersja demo")
    expect(banner).to_contain_text("Demo do", timeout=COPY_MS)

    # Somebody else at the same time, in English, from the English home page
    other_context = browser.new_context(locale="en-GB")
    other = other_context.new_page()
    other.goto(f"{live_server.url}/en/")
    other.get_by_role("link", name="Try the demo").first.click()
    other.get_by_role("button", name="Start the demo").click()
    other_banner = other.get_by_role("complementary", name="Demo version")
    expect(other_banner).to_be_visible(timeout=COPY_MS)
    assert DemoCopy.objects.count() == 2
    assert Apartment.objects.count() == 6

    # A change is saved in the visitor's own copy
    home = Apartment.objects.get(kind="FAMILY", name="Dom rodzinny")
    page.goto(f"{live_server.url}/apartments/{home.pk}/expenses")
    page.get_by_role("button", name=re.compile("^Dodaj")).first.click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Kwota").fill("12,50")
    dialog.get_by_label("Co", exact=True).fill("Chleb z demo")
    dialog.get_by_role("button", name="Zapisz").click()
    expect(page.get_by_text("Chleb z demo").filter(visible=True)).to_be_visible()
    assert SharedExpense.objects.get(description="Chleb z demo").apartment == home

    # Its end takes the copy with it, the other one stays
    banner.get_by_role("button", name="Zakończ demo").click()
    page.get_by_role("dialog").get_by_role("button", name="Tak").click()
    expect(page.get_by_text("Demo się skończyło")).to_be_visible()
    assert not Apartment.objects.filter(name="Dom rodzinny").exists()
    assert DemoCopy.objects.count() == 1
    assert User.objects.filter(demo=None).count() == 0
    page.goto(f"{live_server.url}/apartments/{home.pk}/expenses")
    expect(page).to_have_url(re.compile("/login"))
    other.reload()
    expect(other_banner).to_be_visible()
    other_context.close()
