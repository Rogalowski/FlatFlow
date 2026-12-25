"""Cloudflare Turnstile on the sign-up form (G10 of stage 16): a check that a person fills it in.

Bots with many addresses could otherwise use up the sign-up limit of the whole server and close the
form for everybody. The browser gets a token from Cloudflare (``TurnstileCheck.vue``) and
Cloudflare tells the server whether it is good; a token works once, for five minutes, and only
from the hostnames listed in Cloudflare. Without both keys there is no check.
"""

import json
import logging
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings

from apps.core.errors import ApiError

logger = logging.getLogger(__name__)

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TIMEOUT = 3  # seconds for each address of theirs; the visitor and one of the few workers wait
MISSING = "missing-input-response"
# Cloudflare's codes about the token. Any other one is not the visitor's fault: a wrong secret, no
# answer
BAD_TOKEN = {MISSING, "invalid-input-response", "timeout-or-duplicate", "bad-request"}


def enabled() -> bool:
    return bool(settings.TURNSTILE_SITE_KEY and settings.TURNSTILE_SECRET_KEY)


def site_key() -> str:
    """The public key for the page; empty when there is no check."""
    return settings.TURNSTILE_SITE_KEY if enabled() else ""


def require_person(token: str) -> None:
    """Refuse a sign-up without a good token. Also when Cloudflare cannot tell: no check would be
    what a bot waits for. ``watch_log`` writes about that at once, and empty keys switch it off."""
    if not enabled():
        return
    found = problems(token) if token else {MISSING}
    if not found:
        return
    outcome = "refused" if found <= BAD_TOKEN else "not checked"
    logger.warning("Security: captcha %s (%s)", outcome, ", ".join(sorted(found)))
    raise ApiError(400, "captcha_failed", "Could not check that a person is signing up")


def problems(token: str) -> set[str]:
    """What Cloudflare has against the token (its error codes); nothing when it is good. The
    address of the visitor is not sent: Cloudflare has seen the browser itself."""
    form = {"secret": settings.TURNSTILE_SECRET_KEY, "response": token}
    request = Request(VERIFY_URL, data=urlencode(form).encode(), method="POST")
    try:
        try:
            response = urlopen(request, timeout=TIMEOUT)  # noqa: S310  # nosec B310 - https
        except HTTPError as exc:
            response = exc  # a wrong secret: status 400 and the same JSON
        with response:
            answer = json.loads(response.read())
        if answer["success"] is True:
            return set()
        return set(map(str, answer["error-codes"])) or {"no-reason"}
    except OSError, HTTPException:
        return {"no-answer"}
    except ValueError, KeyError, TypeError:
        return {"bad-answer"}
