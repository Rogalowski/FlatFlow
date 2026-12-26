"""The public pages (B1, B6-B8 of stage 9): home and privacy policy in both languages, rendered
without the app; robots.txt, sitemap.xml and the favicon in the root; the notice for AI agents."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from django.test import Client
from PIL import Image
from pytest_django import Settings

from apps.accounts.models import User
from config.public import META

SITE = "http://testserver"


def test_a_guest_gets_the_polish_home_page_with_its_seo_tags(
    db: None, client: Client, vite_build: Path, settings: Settings
) -> None:
    response = client.get("/")
    assert response.status_code == 200
    page = response.content.decode()
    assert '<html lang="pl">' in page
    assert "<title>Rozliczanie mediów, zakupy i grafik sprzątania · Mieszkownik</title>" in page
    assert f'<link rel="canonical" href="{SITE}/">' in page
    assert f'<link rel="alternate" hreflang="en" href="{SITE}/en/">' in page
    assert f'<link rel="alternate" hreflang="x-default" href="{SITE}/">' in page
    assert f'<meta property="og:image" content="{SITE}/static/og-image.jpg">' in page
    assert '<meta property="og:locale" content="pl_PL">' in page
    assert 'href="/static/assets/public-def456.css"' in page  # its stylesheet, not the app
    assert "main-abc123.js" not in page
    assert '<div id="app">' not in page
    assert 'href="/login"' in page
    assert "Do Mieszkownika dołącza się z&nbsp;zaproszenia" in page
    for title in ("Rodzina", "Współlokatorzy", "Wynajem", "Wywóz śmieci"):  # stage 13
        assert f">{title}</h3>" in page, title
    assert "Za darmo, bez KSeF i&nbsp;abonamentu" in page
    assert not re.search(r"\bQR\b", page)
    assert 'href="/signup"' not in page  # private mode
    assert 'href="/prywatnosc"' in page
    assert "noindex" not in page
    # Every image it names is in the repository (frontend/public goes to /static/)
    images = set(re.findall(r'(?:src|srcset)="/static/(?!assets/)([^"]+)"', page))
    assert len(images) == 12  # with the screenshots for the dark theme
    missing = [name for name in images if not (settings.FRONTEND_DIR / "public" / name).is_file()]
    assert missing == []


def test_signup_and_the_english_pages(
    db: None,
    client: Client,
    vite_build: Path,
    settings: Settings,
    make_user: Callable[..., User],
) -> None:
    settings.ALLOW_PUBLIC_SIGNUP = True
    home = client.get("/").content.decode()
    assert 'href="/signup"' in home
    assert "zaproszenia" not in home
    english = client.get("/en/").content.decode()
    assert '<html lang="en">' in english
    assert "Everything about your home in&nbsp;one&nbsp;place" in english
    assert "Create an account" in english
    assert 'href="#faq"' in english  # the sections of the page
    # A logged-in user: the app at "/", the button "Open the app" on the English page
    client.force_login(make_user("ola@example.com", "Ola"))
    english = client.get("/en/").content.decode()
    assert "Open the app" in english
    assert ">Log in</a>" not in english


def test_the_privacy_policy_in_both_languages(db: None, client: Client, vite_build: Path) -> None:
    polish = client.get("/prywatnosc")
    assert polish.status_code == 200
    text = polish.content.decode()
    assert "Polityka prywatności serwisu Mieszkownik" in text
    assert "Prezesa Urzędu Ochrony Danych Osobowych" in text
    assert f'<link rel="alternate" hreflang="en" href="{SITE}/en/privacy">' in text
    english = client.get("/en/privacy").content.decode()
    assert "Mieszkownik privacy policy" in english
    assert f'<link rel="canonical" href="{SITE}/en/privacy">' in english
    assert 'href="/prywatnosc" lang="pl"' in english  # the footer: the same page in Polish
    for page in (text, english):
        words = re.sub(r"<[^>]+>", " ", page[page.index("<article") : page.index("</article>")])
        assert "Jacek Rogowski" in words
        assert "[" not in words  # no field left to fill in
        assert "Cloudflare" not in words
    assert client.post("/prywatnosc").status_code == 405
    # /en/ is not the app's: /en gets its slash, an unknown English page is a 404
    assert client.get("/en")["Location"] == "/en/"
    assert client.get("/en/nothing").status_code == 404


def test_the_donation_link_only_when_configured(
    db: None, client: Client, vite_build: Path, settings: Settings
) -> None:
    assert client.get("/api/config/").json()["donate_url"] == ""
    assert "Postaw kawę" not in client.get("/").content.decode()
    settings.DONATE_URL = "https://buycoffee.to/mieszkownik"
    assert client.get("/api/config/").json()["donate_url"] == settings.DONATE_URL
    for path, label in (("/", "Postaw kawę"), ("/en/privacy", "Buy me a coffee")):
        page = client.get(path).content.decode()
        link = f'<a href="{settings.DONATE_URL}" target="_blank" rel="noopener noreferrer"'
        assert link in page and label in page, path
    # The home page asks for it in the section "Za darmo" too, not only in the footer
    assert client.get("/").content.decode().count(link) == 2
    assert "Wpłata jest dobrowolna" in client.get("/").content.decode()


def test_every_page_has_the_contact_address(
    db: None, client: Client, vite_build: Path, settings: Settings
) -> None:
    link = f'<!--email_off--><a href="mailto:{settings.CONTACT_EMAIL}"'
    for path, label, count in (
        ("/", "Kontakt", 2),
        ("/en/", "Contact", 2),
        ("/prywatnosc", "Kontakt", 3),
        ("/en/privacy", "Contact", 3),
    ):
        page = client.get(path).content.decode()
        assert page.count(link) == count, path  # one of them in the footer
        assert f">{label}</a><!--/email_off-->" in page, path


def test_every_page_says_how_to_install_the_app_and_who_made_it(
    db: None, client: Client, vite_build: Path
) -> None:
    for path, language, author, links in (
        ("/", "pl", "Stworzone przez Jacka Rogowskiego", 3),
        ("/en/", "en", "Created by Jacek Rogowski", 3),
        ("/prywatnosc", "pl", "Stworzone przez Jacka Rogowskiego", 1),
        ("/en/privacy", "en", "Created by Jacek Rogowski", 1),
    ):
        page = client.get(path).content.decode()
        assert page.count(f'href="/install?lang={language}"') == links, path
        footer = page[page.index("<footer") :]
        for address, label in (
            ("https://mikr.us", "Powered by Mikrus"),
            ("https://jrogow.mikrus.dev", author),
        ):
            link = f'<a href="{address}" target="_blank" rel="noopener noreferrer"'
            assert link in footer, path
            assert f">{label}</a>" in footer, path


def test_the_app_can_be_installed(settings: Settings) -> None:
    """The browser offers it only with these fields and icons (stage 15)."""
    public = settings.FRONTEND_DIR / "public"
    manifest = json.loads((public / "site.webmanifest").read_text(encoding="utf-8"))
    assert (manifest["id"], manifest["scope"], manifest["display"]) == ("/", "/", "standalone")
    assert manifest["start_url"] == "/login"
    sizes = {}
    for item in manifest["icons"]:
        with Image.open(public / item["src"].removeprefix("/static/")) as image:
            assert item["sizes"] == f"{image.width}x{image.height}", item
        sizes[item.get("purpose", "any"), image.width] = item["type"]
    assert set(sizes) == {("any", 192), ("any", 512), ("maskable", 512)}


def test_the_policy_tells_about_google_only_when_it_is_on(
    db: None, client: Client, vite_build: Path, settings: Settings
) -> None:
    for on in (False, True):
        settings.GOOGLE_CLIENT_ID = settings.GOOGLE_CLIENT_SECRET = "x" if on else ""
        for path in ("/prywatnosc", "/en/privacy"):
            page = client.get(path).content.decode()
            texts = ("<li>Google: ", "<code>__Host-google-login</code>")
            assert all((text in page) is on for text in texts), path


def test_the_policy_tells_about_cloudflare_only_when_it_checks_sign_ups(
    db: None, client: Client, vite_build: Path, settings: Settings
) -> None:
    alone = {"/prywatnosc": "ani skryptów zewnętrznych", "/en/privacy": "or third-party scripts"}
    for on in (False, True):
        settings.TURNSTILE_SITE_KEY = settings.TURNSTILE_SECRET_KEY = "x" if on else ""
        for path, no_scripts in alone.items():
            page = client.get(path).content.decode()
            assert ("Cloudflare" in page) is on, path
            assert (no_scripts in page) is not on, path


def test_visits_are_counted_only_with_the_id_of_umami_and_the_policy_says_so(
    db: None, client: Client, vite_build: Path, settings: Settings
) -> None:
    for on in (False, True):
        settings.UMAMI_WEBSITE_ID = "site-id" if on else ""
        for path in ("/", "/en/", "/prywatnosc", "/login"):
            page = client.get(path).content.decode()
            assert ('<meta name="umami-website" content="site-id">' in page) is on, path
            # Our own script: nothing of a third party runs next to somebody's session
            assert "umami.is/script" not in page, path
        for path in ("/prywatnosc", "/en/privacy"):
            assert ("<li>Umami (Umami" in client.get(path).content.decode()) is on, path


def test_the_demo_is_offered_only_when_it_is_on(
    db: None,
    client: Client,
    vite_build: Path,
    settings: Settings,
    make_user: Callable[..., User],
) -> None:
    pages = {
        "/": ('<a href="/demo?lang=pl"', "Wypróbuj demo", "Jak działa demo?"),
        "/en/": ('<a href="/demo?lang=en"', "Try the demo", "How does the demo work?"),
    }
    policies = {"/prywatnosc": "<li>Demo: to, co wpiszesz", "/en/privacy": "<li>Demo: what you"}
    for on in (False, True):
        settings.ALLOW_DEMO = on
        assert client.get("/api/config/").json()["allow_demo"] is on
        for path, texts in pages.items():
            page = client.get(path).content.decode()
            # At the top and at the bottom of the page
            assert page.count(texts[0]) == (2 if on else 0), path
            assert all((text in page) is on for text in texts), path
            assert 'href="/login"' in page, path
        for path, text in policies.items():
            assert (text in client.get(path).content.decode()) is on, path
    client.force_login(make_user("ola@example.com", "Ola"))
    assert "Try the demo" not in client.get("/en/").content.decode()


def test_no_page_shows_oversized_icons_before_its_stylesheet(
    db: None, client: Client, vite_build: Path
) -> None:
    """An inline svg without its own size fills the window until the stylesheet is there."""
    for path in ("/", "/en/", "/prywatnosc", "/en/privacy"):
        page = client.get(path).content.decode()
        assert '<link rel="stylesheet" href="/static/assets/public-def456.css"' in page, path
        # The styles do not wait for a script: the only one that runs before them sets the theme
        head = page.split('<link rel="stylesheet"')[0]
        early = re.findall(r"<script[^>]*>", head.replace(' type="application/ld+json"', "", 1))
        assert len(early) == (2 if "ld+json" in head else 1), path
        assert 'rel="icon" href="/static/favicon.svg?v=6"' in page, path
        icons = re.findall(r"<svg\b[^>]*>", page)
        assert icons, path
        for icon in icons:
            assert re.search(r'\bwidth="\d+" height="\d+"', icon), (path, icon)


def test_a_guest_may_choose_the_dark_theme(db: None, client: Client, vite_build: Path) -> None:
    """The choice of the app and of the public pages is one: kept in the browser, set before the
    first paint. Every script has the nonce that the Content-Security-Policy asks for."""
    kept = 'localStorage.getItem("mieszkownik.theme") === "dark"'
    for path, label in (("/", "Ciemny motyw"), ("/en/privacy", "Dark theme"), ("/login", "")):
        page = client.get(path).content.decode()
        assert page.index(kept) < page.index("<body"), path
        if label:
            assert f'id="theme-switch" aria-pressed="false" aria-label="{label}"' in page
            assert len(re.findall(r"<script[^>]*public-ghi789.js[^>]*>", page)) == 1, path
        for script in re.findall(r"<script[^>]*>", page):
            assert 'nonce="' in script or "ld+json" in script, (path, script)


def test_the_home_page_tells_search_engines_what_it_is(
    db: None, client: Client, vite_build: Path, settings: Settings
) -> None:
    """JSON-LD with the name of the site at the root only (where Google reads it), the code of
    Search Console, a share image in the language of the page."""
    settings.APP_NAME = "Dom </script>"  # a name cannot end the element

    def graph(path: str) -> list[dict[str, Any]]:
        page = client.get(path).content.decode()
        found = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page)
        return json.loads(found[0])["@graph"] if found else []

    site, app = graph("/")
    assert site == {"@type": "WebSite", "name": "Dom </script>", "url": f"{SITE}/"}
    assert (app["@type"], app["url"], app["offers"]["price"]) == ("WebApplication", f"{SITE}/", "0")
    assert [item["url"] for item in graph("/en/")] == [f"{SITE}/en/"]
    assert graph("/prywatnosc") == []

    assert "google-site-verification" not in client.get("/").content.decode()
    settings.GOOGLE_SITE_VERIFICATION = "abc-123"
    english = client.get("/en/").content.decode()
    assert '<meta name="google-site-verification" content="abc-123">' in english
    assert f'content="{SITE}/static/og-image-en.jpg"' in english
    assert (settings.FRONTEND_DIR / "public" / "og-image-en.jpg").is_file()


def test_titles_and_descriptions_fit_in_the_search_results() -> None:
    for (page, language), (title, description) in META.items():
        assert len(f"{title} · Mieszkownik") <= 60, (page, language)
        assert len(description) <= 160, (page, language)


def test_ai_agents_are_told_not_to_attack(client: Client, settings: Settings) -> None:
    """Found from robots.txt, open to a guest, and nothing else hidden opens with it."""
    path = "/.well-known/ai-security-notice"
    assert client.get("/robots.txt").content.decode().splitlines()[0].endswith(SITE + path)
    notice = client.get(path)
    assert (notice.status_code, notice["Content-Type"]) == (200, "text/plain; charset=utf-8")
    text = notice.content.decode()
    assert f"{SITE} (" in text
    assert f"report what happened to {settings.CONTACT_EMAIL}" in text
    assert "strictly\nprohibited" in text
    assert "{" not in text  # every name filled in
    assert client.post(path).status_code == 405
    assert client.get("/.well-known/").status_code == 404


def test_robots_sitemap_and_favicon(db: None, client: Client) -> None:
    robots = client.get("/robots.txt")
    assert robots["Content-Type"] == "text/plain; charset=utf-8"
    lines = robots.content.decode().splitlines()
    for path in ("/apartments", "/api/", "/admin/", "/auth/", "/notifications"):
        assert f"Disallow: {path}" in lines
    # Linked from the home page: open, so a crawler reads their noindex
    assert "Disallow: /login" not in lines
    assert "Disallow: /signup" not in lines
    assert f"Sitemap: {SITE}/sitemap.xml" in lines

    sitemap = client.get("/sitemap.xml")
    assert sitemap["Content-Type"] == "application/xml; charset=utf-8"
    body = sitemap.content.decode()
    for path in ("/", "/en/", "/prywatnosc", "/en/privacy"):
        assert f"<loc>{SITE}{path}</loc>" in body
    assert f'hreflang="en" href="{SITE}/en/privacy"' in body

    favicon = client.get("/favicon.ico")
    assert (favicon.status_code, favicon["Location"]) == (301, "/static/favicon.ico")
