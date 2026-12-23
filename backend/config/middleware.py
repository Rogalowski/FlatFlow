"""What Django does not do itself: a limit of the request body (S5 of docs/SECURITY_AUDIT.md) and
the ``Permissions-Policy`` header (B11 of stage 9)."""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

# No page of FlatFlow uses the camera, the microphone, the location, payments or USB
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
# What the form around the photo may add to its size
FORM_BYTES = 1024 * 1024


class RequestSizeMiddleware:
    """413 for a body larger than the biggest upload (a cover), before anything reads it. The CSRF
    check parses the form, and Django then writes a file of any size to the disk, also one sent by
    somebody without a session. A body without ``Content-Length`` is empty for Django."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        length = str(request.META.get("CONTENT_LENGTH") or "0")
        limit = settings.COVER_IMAGE_MAX_BYTES + FORM_BYTES
        if length.isdecimal() and int(length) > limit:
            body = {"code": "image_too_large", "detail": "The request is too large"}
            return JsonResponse(body, status=413)
        return self.get_response(request)


class PermissionsPolicyMiddleware:
    """``Permissions-Policy`` on every response, unless a view set its own."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response
