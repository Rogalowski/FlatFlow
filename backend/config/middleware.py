"""What Django does not do itself: limits of the request body and of the number of requests (S5 and
S21 of docs/SECURITY_AUDIT.md), one address of the site (G14 of stage 16) and the
``Permissions-Policy`` header (B11 of stage 9)."""

import logging
import mmap
import struct
import time
from collections.abc import Callable
from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponsePermanentRedirect, JsonResponse

from apps.accounts.services import client_ip, network_of

logger = logging.getLogger(__name__)

# No page of FlatFlow uses the camera, the microphone, the location, payments or USB
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
# What the form around the photo may add to its size
FORM_BYTES = 1024 * 1024
# What a request answered with an error (4xx) costs: people see few of them, a tool that guesses
# addresses and tokens sees hardly anything else. Not a 401: the login page asks who is logged in
ERROR_POINTS = 10
# What each full tenth of a second of the processor costs: most requests take less, a photo drawn
# again takes up to a second of one of the two workers
TENTH_POINTS = 3
# For somebody who opened a page; the application translates the code of the answer
TOO_MANY = (
    "Za dużo zapytań z tego adresu. Spróbuj za minutę.\n"
    "Too many requests from this address. Try again in a minute.\n"
)
# The points of an address in the current minute: (minute, points) under the hash of the address.
# Shared memory, made while the app loads: gunicorn loads it before it forks (--preload), so the
# workers count together, also those started anew after --max-requests
SLOT = struct.Struct("II")
SLOTS = 2**16
POINTS = mmap.mmap(-1, SLOTS * SLOT.size)


class WithoutWwwMiddleware:
    """From ``www.`` to the same page of ``SITE_URL``, where the links in our mails lead. A session
    and an attempt to log in with Google belong to one host, so a second one only gets in the
    way."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        host = str(request.META.get("HTTP_HOST", "")).lower()
        if host == f"www.{urlsplit(settings.SITE_URL).netloc}":
            return HttpResponsePermanentRedirect(settings.SITE_URL + request.get_full_path())
        return self.get_response(request)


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


class RequestRateMiddleware:
    """429 until the next minute for an address over ``REQUESTS_PER_MINUTE``. Never for longer: a
    whole home, or many phones of one operator, may share the address."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        client = network_of(client_ip(request))
        if spend(client, 1) > settings.REQUESTS_PER_MINUTE:
            headers = {"Retry-After": str(60 - int(time.time()) % 60)}
            if request.path.startswith("/api/"):
                body = {"code": "rate_limited", "detail": "Too many requests from this address"}
                return JsonResponse(body, status=429, headers=headers)
            return HttpResponse(TOO_MANY, "text/plain; charset=utf-8", 429, headers=headers)
        start = time.process_time()
        response = self.get_response(request)
        points = int((time.process_time() - start) * 10) * TENTH_POINTS
        if 400 <= response.status_code < 500 and response.status_code != 401:
            points += ERROR_POINTS - 1
        spend(client, points)
        return response


def spend(client: str, points: int) -> int:
    """Add ``points`` to the address and return its sum of this minute. When two workers do it at
    the same moment one may get lost: the limit is not exact and need not be."""
    minute = int(time.time()) // 60
    place = hash(client) % SLOTS * SLOT.size
    counted, before = SLOT.unpack_from(POINTS, place)
    if counted != minute:
        before = 0
    total: int = before + points
    SLOT.pack_into(POINTS, place, minute, total)
    limit = settings.REQUESTS_PER_MINUTE
    if total // limit > before // limit:  # one line for each whole limit, not for each request
        logger.warning("Security: request limit hit from %s", client)
    return total


class PermissionsPolicyMiddleware:
    """``Permissions-Policy`` on every response, unless a view set its own."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response
