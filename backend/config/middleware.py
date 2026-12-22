"""Response headers Django does not set itself (B11 of stage 9)."""

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

# No page of FlatFlow uses the camera, the microphone, the location, payments or USB
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"


class PermissionsPolicyMiddleware:
    """``Permissions-Policy`` on every response, unless a view set its own."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response
