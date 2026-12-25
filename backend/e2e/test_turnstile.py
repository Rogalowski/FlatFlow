"""Signing up with Cloudflare Turnstile (G10 of stage 16) through the built page. Cloudflare is
played by the test; its frame and its script have to get through our Content-Security-Policy."""

import pytest
from playwright.sync_api import Page, expect
from pytest_django import Settings

from apps.accounts.models import User
from apps.accounts.tests.test_turnstile import FakeCloudflare, cloudflare

__all__ = ["cloudflare"]  # the fixture
pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

# As the real one with ``appearance: interaction-only``: nothing to see until it asks for a click
SCRIPT = """
window.turnstile = {
  render(box, options) {
    const frame = document.createElement("iframe")
    frame.src = "https://challenges.cloudflare.com/frame"
    addEventListener("message", (event) => {
      if (event.origin === "https://challenges.cloudflare.com") options.callback(event.data)
    })
    box.append(frame)
    options["before-interactive-callback"]()
    return "w1"
  },
  reset() {},
  remove() {},
}
window.onTurnstile()
"""
FRAME = """<button onclick="parent.postMessage('good-token', '*')">Jestem człowiekiem</button>"""


def test_sign_up_waits_for_the_check(
    cloudflare: FakeCloudflare, settings: Settings, site: str, page: Page
) -> None:
    frames = ["'self'", "https://challenges.cloudflare.com"]  # settings.py, with the key in .env
    settings.SECURE_CSP = settings.SECURE_CSP | {"frame-src": frames}
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url))
    page.route(
        "https://challenges.cloudflare.com/turnstile/**",
        lambda route: route.fulfill(content_type="text/javascript", body=SCRIPT),
    )
    page.route(
        "https://challenges.cloudflare.com/frame",
        lambda route: route.fulfill(content_type="text/html; charset=utf-8", body=FRAME),
    )
    page.goto(f"{site}/signup")
    page.wait_for_load_state("networkidle")
    assert not any("cloudflare" in url for url in asked)  # not before the form is touched
    page.get_by_label("Imię lub nazwa").fill("Ola")
    page.get_by_label("Adres e-mail").fill("ola@example.com")
    page.get_by_role("button", name="Załóż konto").click()
    page.frame_locator("iframe").get_by_role("button", name="Jestem człowiekiem").click()
    expect(page.get_by_text("ola@example.com")).to_be_visible()
    assert User.objects.get(email="ola@example.com").display_name == "Ola"
    assert cloudflare.asked == 1
