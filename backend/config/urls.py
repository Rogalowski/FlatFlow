from django.contrib import admin
from django.urls import URLPattern, URLResolver, path, re_path

from config.api import api
from config.views import media, spa

urlpatterns: list[URLPattern | URLResolver] = [
    path("admin/", admin.site.urls),
    path("api/", api.urls),
    re_path(r"^media/(?P<path>.+)$", media, name="media"),
]
# Every other path is a route of the Vue app (/login, /auth/magic, /apartments/1/billing, ...).
# Not /api, /admin, /static, /media (with or without the slash: APPEND_SLASH or a 404 there) and
# not a file name with an extension in the root (favicon.ico, robots.txt: a real 404)
urlpatterns.append(
    re_path(r"^(?!(?:api|admin|static|media)(?:/|$))(?![^/]+\.\w+/?$).*$", spa, name="spa")
)
