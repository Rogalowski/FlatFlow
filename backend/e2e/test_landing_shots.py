"""The screenshots of the public home page (B10 of stage 9): the dashboard of the fictional
``seed_demo`` apartment, desktop and phone, light and dark, as WebP in ``frontend/public/landing/``
(committed, copied into the build). Not a test of behaviour: ``pytest -m landing e2e`` after
``pnpm build``, whenever the dashboard changes."""

import io

import pytest
from django.core.management import call_command
from PIL import Image
from playwright.sync_api import Browser, ViewportSize
from pytest_django import Settings
from pytest_django.live_server_helper import LiveServer

from e2e.conftest import log_in

pytestmark = [pytest.mark.landing, pytest.mark.django_db(transaction=True)]

SIZES: dict[str, ViewportSize] = {
    "desktop": {"width": 1280, "height": 860},
    "phone": {"width": 390, "height": 844},
}


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", SIZES)
def test_landing_shots(
    live_server: LiveServer, settings: Settings, browser: Browser, size: str, theme: str
) -> None:
    call_command("seed_demo", verbosity=0)
    settings.SITE_URL = live_server.url
    settings.MAGIC_LINK_IN_RESPONSE = True
    out = settings.FRONTEND_DIR / "public" / "landing"
    out.mkdir(parents=True, exist_ok=True)
    context = browser.new_context(viewport=SIZES[size], locale="pl-PL", device_scale_factor=1)
    context.add_init_script(f"localStorage.setItem('mieszkownik.theme', '{theme}')")
    file = out / f"dashboard-{size}{'-dark' if theme == 'dark' else ''}.webp"
    try:
        page = context.new_page()
        log_in(page, live_server.url, "mieszko@demo.invalid")
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(500)  # the chart settles
        shot = page.screenshot(full_page=False)
    finally:
        context.close()
    Image.open(io.BytesIO(shot)).save(file, "WEBP", quality=82)
    assert file.stat().st_size > 10_000
