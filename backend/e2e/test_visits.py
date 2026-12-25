"""Visits counted by Umami (G13 of stage 16) through the built pages: only those open without a
login, not the way in (its address has a token), nothing refused by our Content-Security-Policy."""

import json
import re

import pytest
from playwright.sync_api import Page, Route, expect
from pytest_django import Settings

from e2e.conftest import OWNER, log_in

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_only_the_pages_for_everybody_are_counted(
    settings: Settings, site: str, page: Page
) -> None:
    settings.UMAMI_WEBSITE_ID = "site-id"
    allowed = ["'self'", "https://gateway.umami.is"]  # settings.py, with the id
    settings.SECURE_CSP = settings.SECURE_CSP | {"connect-src": allowed}
    sent: list[dict[str, str]] = []
    problems: list[str] = []
    page.on("console", lambda m: problems.append(m.text) if "Security Policy" in m.text else None)
    page.on("pageerror", lambda error: problems.append(str(error)))

    def umami(route: Route) -> None:
        if route.request.method == "POST":
            sent.append(json.loads(route.request.post_data or "{}")["payload"])
        headers = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*"}
        route.fulfill(status=200, headers=headers, content_type="application/json", body="{}")

    page.route("https://gateway.umami.is/**", umami)
    page.goto(site)
    page.get_by_role("link", name="Zaloguj się").first.click()
    expect(page.get_by_label("Adres e-mail")).to_be_visible()
    log_in(page, site, OWNER)  # the login page again, then a link with a token
    page.get_by_role("link", name="Zakupy").first.click()
    expect(page).to_have_url(re.compile(r"/expenses$"))
    page.goto(f"{site}/prywatnosc")
    page.wait_for_load_state("networkidle")

    visits = [(visit["url"], visit["referrer"]) for visit in sent]
    assert visits == [("/", ""), ("/login", "/"), ("/login", ""), ("/prywatnosc", "")]
    assert {visit["website"] for visit in sent} == {"site-id"}
    assert not any(word in str(sent) for word in ("token", "apartments", OWNER))
    assert problems == []
