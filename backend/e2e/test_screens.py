"""Screenshots of every view for a UI review (not a test of behaviour): ``pytest -m screens e2e``
after ``pnpm build``. Desktop (1440 px) and phone (390 px): a rental with its owner and a tenant on
the data of ``seed_2026``, a family and flatmates on ``seed_demo``; PNG files in
``FLATFLOW_SCREENS_DIR`` (default: ``<temp>/flatflow-screens``).
"""

import os
import re
import tempfile
from datetime import timedelta
from pathlib import Path

import pytest
from django.core.management import call_command
from playwright.sync_api import Browser, Page, ViewportSize
from pytest_django import Settings
from pytest_django.live_server_helper import LiveServer

from apps.accounts.models import User
from apps.apartments.models import Apartment
from apps.cleaning.models import CleaningDutyType
from apps.utilities.models import BillingPeriod
from e2e.conftest import OWNER, TENANT, log_in

pytestmark = [pytest.mark.screens, pytest.mark.django_db(transaction=True)]

OUT = Path(os.environ.get("FLATFLOW_SCREENS_DIR", Path(tempfile.gettempdir()) / "flatflow-screens"))
SIZES: dict[str, ViewportSize] = {
    "desktop": {"width": 1440, "height": 900},
    "phone": {"width": 390, "height": 844},
}


def shoot(page: Page, name: str, *, full: bool = True) -> None:
    page.wait_for_load_state("networkidle")
    # A full-page shot does not scroll: images below the fold with loading="lazy" load first
    page.evaluate(
        "document.querySelectorAll('img[loading=lazy]').forEach(i => i.loading = 'eager')"
    )
    page.wait_for_function("[...document.images].every(i => i.complete)")
    page.wait_for_timeout(300)  # charts and transitions settle
    # an open <dialog> lives in the viewport: a full-page shot would shift the page under it
    page.screenshot(path=OUT / f"{name}.png", full_page=full)


@pytest.mark.parametrize("size", SIZES)
def test_screens(site: str, browser: Browser, size: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    apartment = Apartment.objects.get()
    november = BillingPeriod.objects.get(year=2026, month=11).pk
    base = f"{site}/apartments/{apartment.pk}"

    context = browser.new_context(viewport=SIZES[size], locale="pl-PL")
    try:
        page = context.new_page()
        page.goto(f"{site}/")  # the public pages (stage 9)
        shoot(page, f"{size}-00-home")
        page.goto(f"{site}/prywatnosc")
        shoot(page, f"{size}-00-privacy")
        page.goto(f"{site}/login")
        shoot(page, f"{size}-01-login")
        log_in(page, site, OWNER)
        shoot(page, f"{size}-02-dashboard")
        page.get_by_role("button", name="Mieszkania").click()  # the switcher, open
        shoot(page, f"{size}-02-switcher", full=False)
        page.keyboard.press("Escape")
        for number, (name, path) in enumerate(
            [
                ("billing", "/billing"),
                ("period", f"/billing/{november}"),
                ("charts", "/billing/charts"),
                ("tariffs", "/billing/tariffs"),
                ("expenses", "/expenses"),
                ("cleaning", "/cleaning"),
                ("maintenance", "/maintenance"),
                ("reports", "/reports"),
                ("settings", "/settings"),
            ],
            start=3,
        ):
            page.goto(base + path)
            shoot(page, f"{size}-{number:02}-{name}")
        page.goto(f"{base}/billing/{november}")
        page.locator("tbody tr").first.click()
        shoot(page, f"{size}-11-share", full=False)
    finally:
        context.close()

    context = browser.new_context(viewport=SIZES[size], locale="pl-PL")
    try:
        page = context.new_page()
        log_in(page, site, TENANT)
        shoot(page, f"{size}-12-tenant-dashboard")
        page.goto(f"{base}/billing/{november}")
        shoot(page, f"{size}-13-tenant-period")
    finally:
        context.close()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("kind", ["FAMILY", "SHARED"])
def test_screens_of_a_home(
    live_server: LiveServer, settings: Settings, browser: Browser, size: str, kind: str
) -> None:
    """The kinds of stage 13 besides a rental: what their owner sees."""
    OUT.mkdir(parents=True, exist_ok=True)
    call_command("seed_demo", verbosity=0)
    settings.SITE_URL = live_server.url
    settings.MAGIC_LINK_IN_RESPONSE = True
    Apartment.objects.update(kind=kind)
    apartment = Apartment.objects.get()
    newest = apartment.billing_periods.order_by("-date_from")[0].pk
    base = f"{live_server.url}/apartments/{apartment.pk}"
    name = f"{size}-{kind.lower()}"
    context = browser.new_context(viewport=SIZES[size], locale="pl-PL")
    try:
        page = context.new_page()
        log_in(page, live_server.url, "mieszko@demo.invalid")
        shoot(page, f"{name}-1-dashboard")
        for number, path in enumerate(
            ["waste", "billing", f"billing/{newest}", "expenses", "settings"], start=2
        ):
            page.goto(f"{base}/{path}")
            shoot(page, f"{name}-{number}-{path.partition('/')[0]}")
        page.goto(f"{base}/settings?tab=tenants")
        shoot(page, f"{name}-7-people")
        page.goto(f"{base}/waste")
        page.get_by_role("button", name="Dodaj terminy").click()
        page.get_by_label("Pierwszy odbiór").fill("2027-01-04")
        shoot(page, f"{name}-8-add-dates", full=False)
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Wczytaj plik .ics").click()
        event = "BEGIN:VEVENT\nUID:{0}\nSUMMARY:{1}\nDTSTART;VALUE=DATE:2027010{0}\nEND:VEVENT\n"
        names = ["Papier i szkło", "Odpady zmieszane", "Choinki"]
        text = "".join(event.format(i, n) for i, n in enumerate(names, start=4))
        page.get_by_label("Plik kalendarza").set_input_files(
            {
                "name": "odpady.ics",
                "mimeType": "text/calendar",
                "buffer": f"BEGIN:VCALENDAR\n{text}END:VCALENDAR\n".encode(),
            }
        )
        page.get_by_text("Choinki").first.wait_for()
        shoot(page, f"{name}-9-import", full=False)
    finally:
        context.close()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_screens_of_the_themes(
    live_server: LiveServer, settings: Settings, browser: Browser, size: str, theme: str
) -> None:
    """Every section on the light and the dark theme, with the hardest colours: a white duty and a
    person in yellow."""
    OUT.mkdir(parents=True, exist_ok=True)
    call_command("seed_demo", verbosity=0)
    settings.SITE_URL = live_server.url
    settings.MAGIC_LINK_IN_RESPONSE = True
    Apartment.objects.update(kind="SHARED")
    apartment = Apartment.objects.get()
    CleaningDutyType.objects.filter(sort_order=1).update(color_hex="#FFFFFF")
    User.objects.filter(display_name="Bartek").update(color_hex="#FACC15")
    this_week, *_ = apartment.cleaning_slots.all()
    for days, duty in ((2, 0), (2, 1), (4, 1)):
        assignment = this_week.assignments.create(
            duty_type=apartment.cleaning_duties.all()[duty],
            assigned_date=this_week.week_start + timedelta(days=days),
        )
        assignment.assigned_users.set(User.objects.filter(tenancies__apartment=apartment)[:2])
    newest = apartment.billing_periods.order_by("-date_from")[0].pk
    base = f"{live_server.url}/apartments/{apartment.pk}"
    name = f"{theme}-{size}"
    context = browser.new_context(viewport=SIZES[size], locale="pl-PL")
    try:
        page = context.new_page()
        log_in(page, live_server.url, "mieszko@demo.invalid")
        if theme == "dark":
            if size == "phone":
                page.get_by_role("button", name="Więcej").click()
            page.get_by_role("button", name="Ciemny motyw").click()
        shoot(page, f"{name}-01-dashboard")
        page.goto(f"{base}/cleaning")
        shoot(page, f"{name}-02-cleaning-month")
        page.get_by_role("button", name="Tydzień", exact=True).click()
        shoot(page, f"{name}-03-cleaning-week")
        page.get_by_role("button", name="Lista", exact=True).click()
        shoot(page, f"{name}-04-cleaning-list")
        for number, path in enumerate(
            [
                "waste",
                "billing",
                f"billing/{newest}",
                "billing/charts",
                "billing/tariffs",
                "expenses",
                "maintenance",
                "reports",
                "settings",
                "settings?tab=tenants",
            ],
            start=5,
        ):
            page.goto(f"{base}/{path}")
            shoot(page, f"{name}-{number:02}-{re.sub(r'[^a-z]+', '-', path).strip('-')}")
        page.get_by_role("button", name="Akcje").nth(1).click()
        page.get_by_role("button", name="Edytuj").click()
        shoot(page, f"{name}-15-co-manager", full=False)
    finally:
        context.close()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_screens_of_the_demo(
    live_server: LiveServer, settings: Settings, browser: Browser, size: str, theme: str
) -> None:
    """Stage 14: the way in, each of the three homes and what the demo has instead of the parts
    that need a real account."""
    OUT.mkdir(parents=True, exist_ok=True)
    settings.ALLOW_DEMO = True
    site = live_server.url
    name = f"demo-{theme}-{size}"
    context = browser.new_context(viewport=SIZES[size], locale="pl-PL")
    context.add_init_script(f"localStorage.setItem('mieszkownik.theme', '{theme}')")
    try:
        page = context.new_page()
        page.set_default_timeout(10_000)
        if theme == "light":
            page.goto(site)
            shoot(page, f"{name}-01-home")
        page.goto(f"{site}/login")
        shoot(page, f"{name}-02-login")
        page.goto(f"{site}/demo")
        shoot(page, f"{name}-03-start")
        page.get_by_role("button", name="Rozpocznij demo").click()
        page.get_by_role("complementary", name="Wersja demo").wait_for()
        for apartment in Apartment.objects.order_by("kind"):
            page.goto(f"{site}/apartments/{apartment.pk}")
            shoot(page, f"{name}-04-{apartment.kind.lower()}")
        rental = Apartment.objects.get(kind="RENTAL").pk
        page.goto(f"{site}/apartments/{rental}/settings")
        shoot(page, f"{name}-05-settings")
        page.goto(f"{site}/apartments/{rental}/settings?tab=tenants")
        page.get_by_role("button", name="Dodaj mieszkańca").click()
        page.get_by_label("Adres e-mail").fill("ktos@example.com")
        shoot(page, f"{name}-06-tenant", full=False)
        page.keyboard.press("Escape")
        if size == "phone":
            page.get_by_role("button", name="Więcej").click()
        page.get_by_role("button", name="Moje konto").last.click()
        shoot(page, f"{name}-07-account", full=False)
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Zakończ demo").first.click()
        shoot(page, f"{name}-08-end", full=False)
    finally:
        context.close()
