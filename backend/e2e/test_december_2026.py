"""The acceptance test of stage 5 in a browser: the owner enters December 2026 by hand (the seed
ends with November), a tenant sees the bill with the QR code and the PDF, the owner records the
payment.

Runs against the frontend build (``pnpm build``) on a live server started by pytest (the
``live_server`` fixture); the login takes the link from the page (``MAGIC_LINK_IN_RESPONSE``).
``pytest -m e2e``; the browser once: ``python -m playwright install chromium``.
"""

import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.utils import timezone
from playwright.sync_api import Browser, Page, expect

from apps.notifications.models import Notification
from apps.utilities.models import BillingPeriod, UtilityParticipantShare
from apps.utilities.services.billing import period_total
from e2e.conftest import OWNER, TENANT, log_in

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

# utility -> meter -> (start of the value suggested from November, December reading)
DECEMBER: list[tuple[str, dict[str, tuple[str, str]]]] = [
    ("Gaz", {"Gazomierz": ("3518", "3641.5")}),
    ("Prąd", {"Licznik prądu": ("7809", "7992")}),
    ("Woda i ścieki", {"Wodomierz 1": ("496", "500.2"), "Wodomierz 2": ("304", "308.1")}),
    ("Śmieci", {}),
    ("Internet 0,6 Gb/s", {}),
]


def open_billing(page: Page, site: str, email: str) -> None:
    log_in(page, site, email)
    page.get_by_role("link", name="Media", exact=True).click()


def enter_readings(page: Page, name: str, meters: dict[str, tuple[str, str]]) -> None:
    """The period came with every utility (G7 of stage 6): the owner types the readings."""
    row = page.locator("li", has_text=name).first
    expect(row).to_be_visible()
    if not meters:
        return
    expect(row.get_by_text("Brak odczytu licznika")).to_be_visible()
    row.get_by_role("button", name="Edytuj").click()
    dialog = page.get_by_role("dialog", name="Edytuj medium")
    for meter, (suggested, after) in meters.items():
        tile = dialog.locator("fieldset > div", has_text=meter)
        # "before" comes from the November reading and stays editable
        expect(tile.get_by_label("Stan przed")).to_have_value(re.compile(rf"^{suggested}[.,]"))
        tile.get_by_label("Stan po").fill(after)
    dialog.get_by_role("button", name="Zapisz").click()
    expect(dialog).to_be_hidden()
    expect(
        page.locator("li", has_text=name).first.get_by_text("Brak odczytu licznika")
    ).to_have_count(0)


def test_owner_enters_december_and_the_tenant_pays(site: str, page: Page, browser: Browser) -> None:
    # The owner creates the period (with every utility at once) and types the readings
    open_billing(page, site, OWNER)
    page.get_by_role("button", name="Nowy okres").click()
    dialog = page.get_by_role("dialog", name="Nowy okres")
    dialog.get_by_label(re.compile(r"^Miesiąc")).select_option("12")  # not "Rodzaj: Pełny miesiąc"
    dialog.get_by_label(re.compile(r"^Rok")).select_option("2026")
    dialog.get_by_label("Data spisu liczników").fill("2026-12-31")
    everything = dialog.get_by_role("checkbox", name=re.compile(r"Dodaj od razu wszystkie aktywne"))
    expect(everything).to_be_checked()
    dialog.get_by_role("button", name="Zapisz").click()
    expect(page.get_by_role("heading", name="12/2026")).to_be_visible()
    for name, meters in DECEMBER:
        enter_readings(page, name, meters)

    page.get_by_role("button", name="Przelicz").click()
    expect(page.get_by_text("Przeliczono")).to_be_visible()
    expect(page.locator("tbody tr")).to_have_count(3)
    page.get_by_role("button", name="Publikuj").click()
    page.get_by_role("dialog", name="Publikuj").get_by_role("button", name="Publikuj").click()
    expect(page.get_by_text("Opublikowane", exact=True)).to_be_visible()

    period = BillingPeriod.objects.get(year=2026, month=12)
    shares = {s.tenancy.user.display_name: s for s in period.shares.select_related("tenancy__user")}
    assert period.status == BillingPeriod.Status.PUBLISHED
    assert sorted(shares) == ["Jacek", "Przemek", "Remik"]
    assert sum(s.media_total for s in shares.values()) == period_total(period) > 0
    assert period.due_date == timezone.localdate() + timedelta(days=7)
    told = Notification.objects.filter(event_type=Notification.Event.BILL_PUBLISHED)
    assert sorted(told.values_list("recipient__display_name", flat=True)) == ["Przemek", "Remik"]

    # The tenant sees his share with the QR code for the transfer and gets the PDF
    context = browser.new_context()
    try:
        tenant = context.new_page()
        open_billing(tenant, site, TENANT)
        # "/" escaped: Playwright passes the pattern on as a /regex/
        tenant.get_by_role("button", name=re.compile(r"^12\/2026")).click()
        expect(tenant.get_by_text("Nieopłacone", exact=True)).to_be_visible()
        # only his own share: not the other tenant's, not the owner's table of all shares
        expect(tenant.get_by_role("heading", name="Przemek")).to_be_visible()
        expect(tenant.get_by_text("Remik")).to_have_count(0)
        expect(tenant.get_by_text("Udziały lokatorów")).to_have_count(0)
        qr = tenant.get_by_role("img", name="Kod QR do przelewu")
        expect(qr).to_be_visible()
        # decode() waits for the image and rejects a broken one
        assert qr.evaluate("img => img.decode().then(() => img.naturalWidth)") > 0
        with tenant.expect_download() as download:
            tenant.locator("a[href*='/export-pdf/?lang=pl']").click()
        assert download.value.suggested_filename.endswith(".pdf")
        assert Path(download.value.path()).read_bytes().startswith(b"%PDF-")

        # The owner records the whole payment; the tenant sees the share paid, without a QR
        page.locator("tbody tr", has_text="Przemek").click()
        panel = page.get_by_role("dialog", name="Udział")
        panel.get_by_role("button", name="Dodaj wpłatę").click()
        expect(panel.get_by_text("Opłacone", exact=True)).to_be_visible()
        paid = UtilityParticipantShare.objects.get(pk=shares["Przemek"].pk)
        assert (paid.payment_status, paid.remaining_amount) == ("PAID", Decimal("0.00"))

        tenant.reload()
        expect(tenant.get_by_text("Opłacone", exact=True)).to_be_visible()
        expect(qr).to_have_count(0)
    finally:
        context.close()
