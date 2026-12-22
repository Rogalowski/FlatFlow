"""Screenshots of every view for a UI review (not a test of behaviour): ``pytest -m screens e2e``
after ``pnpm build``. Desktop (1280 px) and phone (390 px), owner and tenant, on the data of
``seed_2026``; PNG files in ``FLATFLOW_SCREENS_DIR`` (default: ``<temp>/flatflow-screens``).
"""

import os
import tempfile
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, ViewportSize

from apps.apartments.models import Apartment
from apps.utilities.models import BillingPeriod
from e2e.conftest import OWNER, TENANT, log_in

pytestmark = [pytest.mark.screens, pytest.mark.django_db(transaction=True)]

OUT = Path(os.environ.get("FLATFLOW_SCREENS_DIR", Path(tempfile.gettempdir()) / "flatflow-screens"))
SIZES: dict[str, ViewportSize] = {
    "desktop": {"width": 1280, "height": 860},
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
