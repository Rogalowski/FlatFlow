"""Logging in to an installed app (stage 15). On an iPhone it has its own cookies, so the link from
the mail logs in the browser only: the app takes the code from the same mail. Where the app shares
the cookies of the browser, coming back to its window is enough."""

import re

import pytest
from django.core import mail
from playwright.sync_api import Browser, Page, expect

from e2e.conftest import OWNER

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

DASHBOARD = re.compile(r"/apartments/\d+/?$")


def ask(page: Page, site: str) -> tuple[str, str]:
    """Ask for the mail on the login page; the link and the code in it."""
    page.goto(f"{site}/login")
    return send(page)


def send(page: Page) -> tuple[str, str]:
    page.get_by_label("Adres e-mail").fill(OWNER)
    page.get_by_role("button", name="Wyślij link do logowania").click()
    expect(page.get_by_label("Kod z wiadomości")).to_be_visible()
    body = str(mail.outbox[-1].body)
    link, code = re.search(r"http\S+", body), re.search(r"^\d{4} \d{4}$", body, re.MULTILINE)
    assert link and code, body
    return link.group(), code.group()


def test_the_code_logs_in_the_app_and_the_link_only_the_browser(
    site: str, page: Page, browser: Browser
) -> None:
    _, code = ask(page, site)
    page.get_by_label("Kod z wiadomości").fill("0000 0000")
    page.get_by_role("button", name="Zaloguj się").click()
    expect(page.get_by_role("alert")).to_contain_text("Ten kod nie działa.")
    # The phone closed the app while its owner was reading the mail
    page.goto(f"{site}/login")
    page.get_by_label("Kod z wiadomości").fill(code)
    page.get_by_role("button", name="Zaloguj się").click()
    expect(page).to_have_url(DASHBOARD)

    # The link of another mail, opened in a browser with its own cookies
    app = browser.new_context(locale="pl-PL")
    phone = app.new_page()
    link, _ = ask(phone, site)
    safari = browser.new_context(locale="pl-PL")
    opened = safari.new_page()
    opened.goto(link)
    expect(opened).to_have_url(DASHBOARD)
    phone.evaluate("window.dispatchEvent(new Event('focus'))")
    phone.wait_for_timeout(500)
    expect(phone.get_by_label("Kod z wiadomości")).to_be_visible()
    safari.close()

    # And in the browser the app shares its cookies with
    phone.get_by_role("button", name="Wyślij ponownie albo zmień adres").click()
    link, _ = send(phone)
    tab = app.new_page()
    tab.goto(link)
    expect(tab).to_have_url(DASHBOARD)
    phone.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(phone).to_have_url(DASHBOARD)
    app.close()
