"""Login with Google (stage 16): OpenID Connect, the authorization code flow with PKCE, over
``urllib`` (no new dependency).

Google proves only that a mailbox is the visitor's, as opening a link from our mail does. So
only the address is kept, and the same account opens either way. What an attempt has to
remember travels in a signed cookie: a click on the button writes nothing to the database.
"""

import base64
import hashlib
import json
import logging
import re
import secrets
import time
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core import signing
from django.db import IntegrityError, transaction
from django.utils.crypto import constant_time_compare

from apps.accounts.models import User
from apps.accounts.services import may_log_in, unconfirmed_accounts
from apps.apartments.access import is_locked_out
from apps.core.errors import ApiError

logger = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105  # nosec B105 - an address
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
TIMEOUT = 5  # seconds; the visitor waits, and so does one of the few workers
ATTEMPT_AGE = 600  # seconds from the button to the way back
ATTEMPT_SALT = "accounts.google.attempt"
TICKET_SALT = "accounts.google.ticket"


def enabled() -> bool:
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def require_enabled() -> None:
    if not enabled():
        raise ApiError(403, "google_disabled", "Login with Google is switched off")


def cookie_name() -> str:
    """With the ``__Host-`` prefix where the session cookie has it: a page on another subdomain
    could otherwise plant its own attempt here and log the visitor in to somebody else's account."""
    prefix = "__Host-" if settings.SESSION_COOKIE_NAME.startswith("__Host-") else ""
    return f"{prefix}google-login"


def _redirect_uri() -> str:
    return f"{settings.SITE_URL}/auth/google"


def start() -> tuple[str, str]:
    """The address of Google's login page and the value of the cookie for the way back."""
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    digest = hashlib.sha256(verifier.encode()).digest()
    query = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": _redirect_uri(),
        "response_type": "code",
        "scope": "openid email",
        "state": state,
        "nonce": nonce,
        "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
        "code_challenge_method": "S256",
        "prompt": "select_account",  # a shared computer: never the last person without asking
    }
    attempt = signing.dumps([state, nonce, verifier], salt=ATTEMPT_SALT)
    return f"{AUTH_URL}?{urlencode(query)}", attempt


def proved_address(code: str, state: str, attempt: str) -> str:
    """The address Google vouches for, after the way back with ``code`` and ``state``."""
    try:
        expected, nonce, verifier = signing.loads(attempt, salt=ATTEMPT_SALT, max_age=ATTEMPT_AGE)
    except signing.BadSignature:  # also an expired one
        raise _refusal("no attempt") from None
    if not constant_time_compare(state, expected):
        raise _refusal("state")
    claims = _claims(_id_token(code, verifier))
    if claims.get("iss") not in ISSUERS or claims.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise _refusal("not for us")
    if not constant_time_compare(str(claims.get("nonce")), nonce):
        raise _refusal("nonce")
    if not isinstance(claims.get("exp"), int) or claims["exp"] <= time.time():
        raise _refusal("expired")
    address = str(claims.get("email") or "").strip().lower()
    # Google answers for the mailboxes it runs. Another address was confirmed once, maybe years
    # ago: the mailbox may be somebody else's by now
    runs_it = address.endswith("@gmail.com") or bool(claims.get("hd"))
    if not address or claims.get("email_verified") is not True or not runs_it:
        raise ApiError(403, "google_unconfirmed", "Google does not vouch for this address")
    return address


def _id_token(code: str, verifier: str) -> str:
    """Exchange the code for the ID token."""
    form = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": _redirect_uri(),
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }
    request = Request(TOKEN_URL, data=urlencode(form).encode(), method="POST")
    try:
        with urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310  # nosec B310 - https
            return str(json.loads(response.read())["id_token"])
    except HTTPError as exc:
        raise _refusal(f"{exc.code} {_error_name(exc)}") from None
    except URLError, OSError, HTTPException:
        raise _refusal("network") from None
    except ValueError, KeyError, TypeError:
        raise _refusal("bad answer") from None


def _error_name(exc: HTTPError) -> str:
    """Google's own name of the error: ``invalid_client`` means a wrong secret in ``.env``. (A wrong
    client id, or our address missing in Google Cloud, it shows on its own page.)"""
    try:
        name = str(json.loads(exc.read())["error"])
    except OSError, HTTPException, ValueError, KeyError, TypeError:
        return ""
    return name if re.fullmatch(r"[a-z_]{1,40}", name) else ""


def _claims(id_token: str) -> dict[str, Any]:
    """What the token says. Its signature is not checked: it came straight from Google over HTTPS
    in answer to our secret, and Google's documentation allows that."""
    try:
        payload = id_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except IndexError, ValueError:
        raise _refusal("bad token") from None
    if not isinstance(claims, dict):
        raise _refusal("bad token")
    return claims


def _refusal(reason: str) -> ApiError:
    logger.warning("Security: Google login refused (%s)", reason)
    return ApiError(400, "google_failed", "Login with Google failed")


def account(address: str) -> User | None:
    """The account a proved address opens. ``None``: there is none and the visitor may make one.
    One that nobody has logged in to counts as none: the name in it may be somebody's joke."""
    user = User.objects.filter(email=address).first()
    fresh = user is None or unconfirmed_accounts().filter(pk=user.pk).exists()
    if fresh and settings.ALLOW_PUBLIC_SIGNUP:
        return None
    if user is None:
        raise ApiError(403, "google_no_account", "No account with this address")
    if is_locked_out(user):
        logger.warning("Security: Google login of the cut-off user %s", user.pk)
        raise ApiError(403, "access_revoked", "Access to the apartment has been revoked")
    if not may_log_in(user):
        raise _refusal(f"closed account of user {user.pk}")
    return user


def ticket(address: str) -> str:
    """For the page that asks for the name: this address has been proved."""
    return signing.dumps(address, salt=TICKET_SALT)


def sign_up(proof: str, display_name: str, language: str) -> User:
    """A new account for the address of a ticket. The ticket works once: it opens no account that
    somebody has already logged in to."""
    if not settings.ALLOW_PUBLIC_SIGNUP:
        raise ApiError(403, "signup_disabled", "Public signup is disabled")
    try:
        ttl = settings.MAGIC_LINK_LOGIN_TTL_MINUTES * 60
        address = signing.loads(proof, salt=TICKET_SALT, max_age=ttl)
    except signing.BadSignature:
        raise _refusal("ticket") from None
    profile = {"display_name": display_name, "preferred_language": language}
    try:
        with transaction.atomic():
            return User.objects.create_user(address, **profile)
    except IntegrityError:  # the address is taken
        if not unconfirmed_accounts().filter(email=address).update(**profile):
            raise _refusal("used ticket") from None
    return User.objects.get(email=address)
