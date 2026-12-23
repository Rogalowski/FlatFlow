"""The public pages, rendered by Django without the app's scripts (B1, B6-B8 of stage 9): the
home page (``/`` for guests, ``/en/``), the privacy policy, ``robots.txt``, ``sitemap.xml``.

A logged-in user gets the app at ``/`` as before; the English home page and the policy are for
everybody (their button then opens the app)."""

from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import render
from django.templatetags.static import static
from django.views.decorators.http import require_safe

from config.views import spa

# (page, language) -> path; the sitemap and the hreflang links come from here
PAGES: dict[tuple[str, str], str] = {
    ("home", "pl"): "/",
    ("home", "en"): "/en/",
    ("privacy", "pl"): "/prywatnosc",
    ("privacy", "en"): "/en/privacy",
}
# robots.txt: the app, its API and the admin are not for search engines. /login and /signup stay
# open: the home page links them, and a crawler must be able to read their noindex
PRIVATE = ("/apartments", "/api/", "/admin/", "/auth/", "/notifications")
# The <title> (the template adds " · Mieszkownik"; at most about 60 characters in all, or search
# results cut the brand off) and the description of each page (also Open Graph)
META: dict[tuple[str, str], tuple[str, str]] = {
    ("home", "pl"): (
        "Domowe rachunki, zakupy, sprzątanie i serwis",
        "Darmowa aplikacja dla rodziny, współlokatorów i właścicieli mieszkań: koszty mediów, "
        "wspólne zakupy, grafik sprzątania, serwis i terminy wywozu śmieci.",
    ),
    ("home", "en"): (
        "Home bills, shopping, cleaning and maintenance",
        "A free app for families, flatmates and landlords: utility costs, shared shopping, a "
        "cleaning rota, maintenance and waste collection dates.",
    ),
    ("privacy", "pl"): (
        "Polityka prywatności",
        "Jakie dane przetwarza Mieszkownik, w jakim celu, komu je przekazuje i jakie masz prawa.",
    ),
    ("privacy", "en"): (
        "Privacy policy",
        "What data Mieszkownik processes, why, who receives it and what your rights are.",
    ),
}


def _page(request: HttpRequest, page: str, language: str) -> HttpResponse:
    site = settings.SITE_URL
    title, description = META[page, language]
    context: dict[str, Any] = {
        "app_name": settings.APP_NAME,
        "language": language,
        "locale": "pl_PL" if language == "pl" else "en_GB",
        "page": page,
        "title": title,
        "description": description,
        "site_url": site,
        "canonical": site + PAGES[page, language],
        "alternates": {lang: site + PAGES[page, lang] for lang in ("pl", "en")},
        "paths": {lang: PAGES[page, lang] for lang in ("pl", "en")},
        "home_url": PAGES["home", language],
        "privacy_url": PAGES["privacy", language],
        "other_url": PAGES[page, "en" if language == "pl" else "pl"],
        "signed_in": request.user.is_authenticated,
        "allow_signup": settings.ALLOW_PUBLIC_SIGNUP,
        "allow_demo": settings.ALLOW_DEMO,
        "donate_url": settings.DONATE_URL,
        "contact_email": settings.CONTACT_EMAIL,
        "og_image": site + static("og-image.jpg"),
    }
    return render(request, f"public/{page}.{language}.html", context)


@require_safe
def home(request: HttpRequest) -> HttpResponse:
    """Guests: the Polish home page; a logged-in user: the app (its home view)."""
    if request.user.is_authenticated:
        return spa(request)
    return _page(request, "home", "pl")


@require_safe
def home_en(request: HttpRequest) -> HttpResponse:
    return _page(request, "home", "en")


@require_safe
def privacy(request: HttpRequest, language: str) -> HttpResponse:
    return _page(request, "privacy", language)


@require_safe
def robots(request: HttpRequest) -> HttpResponse:
    lines = ["User-agent: *", *(f"Disallow: {path}" for path in PRIVATE)]
    lines += ["", f"Sitemap: {settings.SITE_URL}/sitemap.xml", ""]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


@require_safe
def sitemap(request: HttpRequest) -> HttpResponse:
    """The public pages, each with its other language (``xhtml:link``)."""
    site = settings.SITE_URL
    urls = []
    for (page, _language), path in PAGES.items():
        links = "".join(
            f'<xhtml:link rel="alternate" hreflang="{lang}" href="{site}{PAGES[page, lang]}"/>'
            for lang in ("pl", "en")
        )
        urls.append(f"<url><loc>{site}{path}</loc>{links}</url>")
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">' + "".join(urls) + "</urlset>\n"
    )
    return HttpResponse(body, content_type="application/xml; charset=utf-8")


@require_safe
def favicon(request: HttpRequest) -> HttpResponsePermanentRedirect:
    """Browsers and crawlers ask the root; the file is a static one (``frontend/public``)."""
    return HttpResponsePermanentRedirect(static("favicon.ico"))
