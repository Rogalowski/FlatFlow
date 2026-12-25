"""No page breaks the Content-Security-Policy (B2 of stage 9): the browser reports every refused
script, style, image or connection; the public pages, the views of the app (with the chart and
the dialogs) and the admin must not trigger one."""

import pytest
from playwright.sync_api import ConsoleMessage, Page

from apps.accounts.models import User
from apps.utilities.models import BillingPeriod
from e2e.conftest import OWNER, log_in

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_no_page_violates_the_content_security_policy(site: str, page: Page) -> None:
    refused: list[str] = []

    def watch(message: ConsoleMessage) -> None:
        if message.type == "error" and "Content Security Policy" in message.text:
            refused.append(f"{page.url}: {message.text}")

    page.on("console", watch)
    page.on("pageerror", lambda error: refused.append(f"{page.url}: {error}"))
    # The violation events as well (Chrome also logs them, this catches the report-only ones)
    page.add_init_script(
        "document.addEventListener('securitypolicyviolation', (e) =>"
        " console.error('Content Security Policy: ' + e.violatedDirective + ' ' + e.blockedURI))"
    )
    for path in ("/", "/en/", "/prywatnosc", "/login", "/install"):
        page.goto(site + path)
        page.wait_for_load_state("networkidle")

    User.objects.filter(email=OWNER).update(is_staff=True, is_superuser=True)
    log_in(page, site, OWNER)
    base = page.url.rstrip("/")
    # From here on in the dark theme: the inline script of index.html sets it before the first paint
    page.get_by_role("button", name="Ciemny motyw").click()
    november = BillingPeriod.objects.get(year=2026, month=11).pk
    for path in (
        "",
        "/billing",
        f"/billing/{november}",
        "/billing/charts",
        "/billing/tariffs",
        "/expenses",
        "/cleaning",
        "/maintenance",
        "/reports",
        "/settings",
    ):
        page.goto(base + path)
        page.wait_for_load_state("networkidle")
        assert page.locator("html").get_attribute("data-theme") == "dark", path
    page.goto(f"{base}/billing/{november}")
    page.locator("tbody tr").first.click()  # the share panel: transfer details, PDF links
    page.wait_for_load_state("networkidle")
    for path in ("/notifications", "/user-stats", "/admin/", "/admin/apartments/apartment/"):
        page.goto(site + path)
        page.wait_for_load_state("networkidle")
    assert refused == []
    # The watch itself works: an inline script without the nonce is refused and reported
    page.evaluate(
        "() => { const s = document.createElement('script'); s.textContent = '1';"
        " document.head.append(s) }"
    )
    page.wait_for_timeout(300)
    assert any("script-src" in line for line in refused), refused
