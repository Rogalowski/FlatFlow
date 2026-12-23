"""The acceptance test of stage 13 in a browser: a parent creates a home of a family, adds a child
without an e-mail address, a bill without shares or payments, and the days of the waste
collection, which then lead the dashboard."""

import re
from collections.abc import Callable
from datetime import timedelta

import pytest
from django.utils import timezone
from playwright.sync_api import Page, expect
from pytest_django import Settings
from pytest_django.live_server_helper import LiveServer

from apps.accounts.models import User
from apps.apartments.models import Apartment
from apps.utilities.models import BillingPeriod
from e2e.conftest import OWNER

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_a_family_home_from_scratch(
    live_server: LiveServer, settings: Settings, make_user: Callable[..., User], page: Page
) -> None:
    settings.SITE_URL = live_server.url
    settings.MAGIC_LINK_IN_RESPONSE = True
    make_user(OWNER, "Jacek", is_staff=True)
    page.goto(f"{live_server.url}/login")
    page.get_by_label("Adres e-mail").fill(OWNER)
    page.get_by_role("button", name="Wyślij link do logowania").click()
    page.locator("a[href*='/auth/magic?token=']").click()

    # The kind and the modules, then straight to the people of the home
    page.get_by_role("button", name="Nowe mieszkanie").first.click()
    dialog = page.get_by_role("dialog", name="Nowe mieszkanie")
    dialog.get_by_role("radio", name=re.compile("^Rodzina")).check()
    dialog.get_by_role("checkbox", name="Sprzątanie").uncheck()
    dialog.get_by_label("Nazwa").fill("Dom")
    dialog.get_by_role("button", name="Utwórz").click()
    page.get_by_role("button", name="Dodaj domownika").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Imię lub nazwa").fill("Zosia")
    dialog.get_by_role("button", name="Zapisz").click()
    expect(page.get_by_text("bez konta")).to_be_visible()
    expect(page.get_by_role("link", name="Sprzątanie")).to_have_count(0)
    home = Apartment.objects.get()
    assert (home.kind, home.rooms.count(), home.tenancies.count()) == ("FAMILY", 1, 2)

    # One utility with a fixed price, then the bill of the last month: costs only
    page.goto(f"{live_server.url}/apartments/{home.pk}/billing/tariffs")
    page.get_by_role("button", name="Dodaj medium").first.click()
    dialog = page.get_by_role("dialog", name="Dodaj medium")
    dialog.get_by_label("Rodzaj").select_option("INTERNET")
    dialog.get_by_label("Nazwa").fill("Internet")
    dialog.get_by_role("button", name="Zapisz").click()
    page.get_by_role("button", name="Dodaj taryfę").click()
    dialog = page.get_by_role("dialog", name="Dodaj taryfę")
    dialog.get_by_label("Nazwa").first.fill("Światłowód")
    dialog.get_by_label("Obowiązuje od").fill("2026-01-01")
    dialog.get_by_label("VAT (%)").fill("23")
    dialog.get_by_placeholder("Nazwa składnika").fill("Abonament")
    dialog.get_by_role("combobox").last.select_option("FIXED_MONTHLY_FLAT")
    dialog.get_by_placeholder("Cena netto").fill("50")
    dialog.get_by_role("button", name="Zapisz").click()
    expect(dialog).to_be_hidden()
    page.goto(f"{live_server.url}/apartments/{home.pk}/billing")
    page.get_by_role("button", name="Nowy okres").first.click()
    page.get_by_role("dialog", name="Nowy okres").get_by_role("button", name="Zapisz").click()
    page.get_by_role("button", name="Przelicz").click()
    expect(page.get_by_text("61,50").first).to_be_visible()
    period = BillingPeriod.objects.get()
    assert (period.shares.count(), period.due_date) == (0, None)

    # The collections of tomorrow and every two weeks, seen first on the dashboard
    tomorrow = timezone.localdate() + timedelta(days=1)
    page.goto(f"{live_server.url}/apartments/{home.pk}/waste")
    page.get_by_role("button", name="Dodaj terminy").click()
    dialog = page.get_by_role("dialog", name="Dodaj terminy")
    dialog.get_by_label("Rodzaj śmieci").select_option("PAPER")
    dialog.get_by_label("Pierwszy odbiór").fill(tomorrow.isoformat())
    dialog.get_by_label("Do kiedy").fill((tomorrow + timedelta(days=42)).isoformat())
    dialog.get_by_role("button", name="Dodaj terminy (4)").click()
    expect(page.get_by_text("Dodane terminy: 4")).to_be_visible()
    assert home.waste_pickups.count() == 4
    page.get_by_role("link", name="Pulpit").first.click()
    tile = page.locator("section", has=page.get_by_role("heading", name="Śmieci"))
    expect(tile.get_by_text("Jutro")).to_be_visible()
    expect(tile.get_by_text("Papier").first).to_be_visible()
    expect(page.get_by_text("Do zapłaty")).to_have_count(0)
