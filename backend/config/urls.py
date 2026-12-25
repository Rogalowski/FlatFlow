from django.contrib import admin
from django.urls import URLPattern, URLResolver, path, re_path
from django.views.generic import RedirectView

from config import public
from config.api import api
from config.views import media, spa

urlpatterns: list[URLPattern | URLResolver] = [
    # Accounts have no password: staff logs in with a Magic Link, then opens /admin/ (B5 of
    # stage 9); the admin's own login form could never succeed
    path("admin/login/", RedirectView.as_view(url="/login"), name="admin-login"),
    path("admin/", admin.site.urls),
    path("api/", api.urls),
    re_path(r"^media/(?P<path>.+)$", media, name="media"),
    # The public pages (stage 9): guests at "/", the English ones under /en/
    path("", public.home, name="home"),
    path("en/", public.home_en, name="home-en"),
    path("prywatnosc", public.privacy, {"language": "pl"}, name="privacy"),
    path("en/privacy", public.privacy, {"language": "en"}, name="privacy-en"),
    path("robots.txt", public.robots, name="robots"),
    path(public.AI_NOTICE_PATH.lstrip("/"), public.ai_notice, name="ai-notice"),
    path("sitemap.xml", public.sitemap, name="sitemap"),
    path("favicon.ico", public.favicon, name="favicon"),
]
# Every other path is a route of the Vue app (/login, /auth/magic, /apartments/1/billing, ...).
# Not /api, /admin, /static, /media, /en (with or without the slash: APPEND_SLASH or a 404 there;
# /en/ holds the English public pages), not a file name with an extension and nothing hidden
# (/.env, /.git/config): scanners get a real 404
urlpatterns.append(
    re_path(
        r"^(?!(?:api|admin|static|media|en)(?:/|$))(?!(?:.*/)?\.)(?!.*\.\w+/?$).*$", spa, name="spa"
    )
)
