"""The shell of the Vue app, served for every client-side route (Vue Router picks the view), and
the uploaded files."""

from django.conf import settings
from django.http import FileResponse, HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils.cache import patch_cache_control
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_safe
from django.views.static import serve


@require_safe
@ensure_csrf_cookie
def spa(request: HttpRequest) -> HttpResponse:
    """``index.html`` with the Vite entry; also sets the CSRF cookie the app sends back. Not for
    search engines (``noindex``, also in the page): the public pages are in ``config/public.py``.

    ``lang``: the logged-in user's language, else Polish (the app switches it after loading)."""
    user = request.user
    language = getattr(user, "preferred_language", None) or settings.LANGUAGE_CODE
    context = {
        "app_name": settings.APP_NAME,
        "language": language,
        "umami_website_id": settings.UMAMI_WEBSITE_ID,
    }
    response = render(request, "index.html", context)
    response["X-Robots-Tag"] = "noindex"
    return response


@require_safe
def media(request: HttpRequest, path: str) -> HttpResponse | FileResponse:
    """An uploaded file from ``MEDIA_ROOT``, also on the server: no Nginx in front (W1 of stage
    5) and only apartment covers, under random names and verified as images (D25). A new upload
    gets a new name, so the browser keeps the file for a day."""
    response = serve(request, path, document_root=str(settings.MEDIA_ROOT))
    patch_cache_control(response, private=True, max_age=86400)
    return response
