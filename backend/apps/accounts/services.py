"""Magic Link flow: tokens, rate limit, link mails (PL/EN), sessions and request helpers."""

import hashlib
import logging
import secrets
from datetime import timedelta
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpRequest
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.text import slugify
from ninja.utils import check_csrf

from apps.accounts.colors import USER_COLOR_PALETTE, taken_colors_for
from apps.accounts.models import LinkRequest, MagicLoginToken, User
from apps.apartments.access import is_locked_out
from apps.apartments.models import Apartment
from apps.core.errors import ApiError

if TYPE_CHECKING:
    from apps.demo.models import DemoCopy

logger = logging.getLogger(__name__)
# Tokens that open a session; ``DELETE`` only confirms deleting the account (K6 of stage 7)
LOGIN_PURPOSES = (MagicLoginToken.Purpose.LOGIN, MagicLoginToken.Purpose.INVITE)


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def current_user(request: HttpRequest) -> User:
    """The logged-in user of an endpoint with session auth."""
    user = request.user
    if not isinstance(user, User):
        raise ApiError(401, "not_authenticated", "Not logged in")
    return user


def require_csrf(request: HttpRequest) -> None:
    """Django's CSRF check for endpoints without session auth (Ninja checks it only with it).
    Django logs a refusal itself (logger ``django.security.csrf``)."""
    if check_csrf(request) is not None:
        raise ApiError(403, "csrf_failed", "CSRF check failed")


def refuse_demo(user: User) -> None:
    """What a visitor of the public demo may not do (stage 14): anything that sends a message,
    puts a file on the server or reaches a real account."""
    if user.demo_id is not None:
        raise ApiError(403, "demo_unavailable", "Not available in the demo")


def client_ip(request: HttpRequest) -> str:
    """Client address behind ``NUM_PROXIES`` reverse proxies (each appends to X-Forwarded-For)."""
    proxies: int = settings.NUM_PROXIES
    forwarded = [
        part.strip()
        for part in str(request.META.get("HTTP_X_FORWARDED_FOR", "")).split(",")
        if part.strip()
    ]
    if proxies and len(forwarded) >= proxies:
        return forwarded[-proxies]
    return str(request.META.get("REMOTE_ADDR", ""))


def check_rate_limit(email: str, ip: str) -> None:
    """Record a link request, or raise 429 when the e-mail or the IP is over its limit.
    ``email`` may also be a key of another limited action (``telegram:<id>``, ``transfer:<id>``)."""
    since = timezone.now() - timedelta(minutes=settings.MAGIC_LINK_RATE_WINDOW_MINUTES)
    LinkRequest.objects.filter(created_at__lt=since).delete()
    email_hash = sha256(email)
    per_email = LinkRequest.objects.filter(email_hash=email_hash).count()
    per_ip = LinkRequest.objects.filter(ip=ip).count()
    if per_email >= settings.MAGIC_LINK_RATE_PER_EMAIL or per_ip >= settings.MAGIC_LINK_RATE_PER_IP:
        # Security events in the log (stage 9): never the address itself, its hash only
        action = email.split(":", 1)[0] if ":" in email else "link"
        logger.warning("Security: rate limit (%s) hit by %s from %s", action, email_hash[:12], ip)
        raise ApiError(429, "rate_limited", "Too many link requests, try again later")
    LinkRequest.objects.create(email_hash=email_hash, ip=ip)


def get_or_create_user(
    email: str, display_name: str, language: str, last_name: str = "", phone: str = ""
) -> User:
    """Existing account by e-mail (its name and language stay; only an empty last name or
    phone is filled in, K7 of stage 7), or a new one. A person of the demo joins nobody."""
    user = User.objects.filter(email=email).first()
    if user is not None:
        refuse_demo(user)
    if user is None:
        return User.objects.create_user(
            email,
            display_name=display_name,
            preferred_language=language,
            last_name=last_name,
            phone=phone,
        )
    filled = [
        field
        for field, value in (("last_name", last_name), ("phone", phone))
        if value and not getattr(user, field)
    ]
    for field in filled:
        setattr(user, field, last_name if field == "last_name" else phone)
    if filled:
        user.save(update_fields=filled)
    return user


def create_person(
    display_name: str,
    language: str,
    demo: DemoCopy | None = None,
    *,
    has_account: bool = False,
    last_name: str = "",
    phone: str = "",
) -> User:
    """Somebody without an account (a child in a family, D5 of stage 13): a name with a reserved
    address, to which no mail goes; login, sign-up and invitations leave them out. With ``demo``
    a person of that copy, also one shown as having an account."""
    return User.objects.create_user(
        f"person-{uuid4().hex}@no-account.invalid" if demo is None else demo_email(display_name),
        display_name=display_name,
        preferred_language=language,
        last_name=last_name,
        phone=phone,
        has_account=has_account,
        demo=demo,
    )


def demo_email(display_name: str) -> str:
    """The made-up address of a person of the demo (stage 14)."""
    name = slugify(display_name.replace("ł", "l").replace("Ł", "L"))[:40] or "person"
    return f"{name}-{uuid4().hex[:10]}@demo-copy.invalid"


def give_account(user: User, email: str) -> None:
    """The person without an account gets a real address: from now on an account like any other.
    What the bell collected while nobody could read it goes away (old duties, not news). In the
    demo the typed address is neither looked up nor kept (stage 14)."""
    user.email = email if user.demo_id is None else demo_email(user.display_name)
    user.has_account = True
    try:
        with transaction.atomic():
            user.save(update_fields=["email", "has_account"])
            user.notifications.all().delete()
    except IntegrityError as exc:
        raise ApiError(409, "email_taken", "The address already has an account") from exc


def send_link(user: User, purpose: str, apartment: Apartment | None = None) -> str:
    """Create a one-time token and mail its link to the user, in the user's language; returns
    the link. ``DELETE``: the confirmation of deleting the account (its own page and mail)."""
    refuse_demo(user)
    raw = secrets.token_urlsafe(32)
    invite = purpose == MagicLoginToken.Purpose.INVITE
    delete = purpose == MagicLoginToken.Purpose.DELETE
    link = f"{settings.SITE_URL}/auth/{'delete' if delete else 'magic'}?token={raw}"
    template = "invite" if invite else "delete_account" if delete else "login_link"
    ttl = (
        timedelta(hours=settings.MAGIC_LINK_INVITE_TTL_HOURS)
        if invite
        else timedelta(minutes=settings.MAGIC_LINK_LOGIN_TTL_MINUTES)
    )
    MagicLoginToken.objects.create(
        token_hash=sha256(raw),
        user=user,
        purpose=purpose,
        apartment=apartment,
        expires_at=timezone.now() + ttl,
    )
    text = render_to_string(
        f"accounts/email/{template}.{user.preferred_language}.txt",
        {
            "app_name": settings.APP_NAME,
            "user": user,
            "apartment": apartment,
            "link": link,
            "ttl_minutes": settings.MAGIC_LINK_LOGIN_TTL_MINUTES,
            "ttl_hours": settings.MAGIC_LINK_INVITE_TTL_HOURS,
        },
    )
    subject, body = text.split("\n", 1)
    send_mail(" ".join(subject.split()), body.strip() + "\n", None, [user.email])
    if settings.DEBUG:
        # The console mail is quoted-printable (the token is mangled there): print it plainly
        logger.info("Magic link (%s) for %s: %s", purpose, user.email, link)
    return link


def request_login_link(email: str, ip: str) -> str | None:
    """Mail a login link if the account exists and may log in; the caller cannot tell which.
    Returns the link only with ``MAGIC_LINK_IN_RESPONSE`` (development)."""
    check_rate_limit(email, ip)
    user = User.objects.filter(email=email, is_active=True, has_account=True, demo=None).first()
    if user is None or is_locked_out(user):
        return None
    link = send_link(user, MagicLoginToken.Purpose.LOGIN)
    return link if settings.MAGIC_LINK_IN_RESPONSE else None


def signup(email: str, display_name: str, language: str, ip: str) -> None:
    """Public signup (``ALLOW_PUBLIC_SIGNUP``): new account if needed, then a login link.
    An existing account is never changed: the caller does not prove he owns the address."""
    if not settings.ALLOW_PUBLIC_SIGNUP:
        raise ApiError(403, "signup_disabled", "Public signup is disabled")
    check_rate_limit(email, ip)
    user = User.objects.filter(email=email).first() or get_or_create_user(
        email, display_name, language
    )
    may_log_in = user.is_active and user.has_account and user.demo_id is None
    if may_log_in and not is_locked_out(user):
        send_link(user, MagicLoginToken.Purpose.LOGIN)


def consume_token(
    raw: str, purposes: tuple[str, ...] = LOGIN_PURPOSES, user: User | None = None
) -> User:
    """Use up a valid token of one of ``purposes`` and return its user (a deletion link never
    logs in, a login link never deletes). With ``user`` a token of anybody else is refused
    without being used up."""
    now = timezone.now()
    tokens = MagicLoginToken.objects.select_related("user").filter(
        token_hash=sha256(raw), purpose__in=purposes
    )
    if user is not None:
        tokens = tokens.filter(user=user)
    token = tokens.first()
    if token is None or token.used_at is not None or token.expires_at <= now:
        logger.warning("Security: unknown, used or expired link token (%s)", "/".join(purposes))
        raise ApiError(400, "invalid_token", "The link is invalid or has expired")
    # Conditional update: of two concurrent requests with the same token only one wins
    if not MagicLoginToken.objects.filter(pk=token.pk, used_at__isnull=True).update(used_at=now):
        raise ApiError(400, "invalid_token", "The link is invalid or has expired")
    if not token.user.is_active:
        logger.warning("Security: link token of the inactive user %s", token.user_id)
        raise ApiError(400, "invalid_token", "The link is invalid or has expired")
    if is_locked_out(token.user):
        logger.warning("Security: link token of the cut-off user %s", token.user_id)
        raise ApiError(403, "access_revoked", "Access to the apartment has been revoked")
    return token.user


def end_sessions(user: User) -> None:
    """Log the user out of every session: a new session hash invalidates the stored ones."""
    user.set_unusable_password()
    user.save(update_fields=["password"])


def color_options(user: User) -> list[dict[str, str | None]]:
    """Return the 20-color pool with optional co-resident names occupying taken colors."""
    taken = taken_colors_for(user)
    return [{"color_hex": color, "taken_by": taken.get(color)} for color in USER_COLOR_PALETTE]


def update_profile(user: User, changes: dict[str, Any]) -> User:
    """Update profile fields while ensuring ``color_hex`` stays unique across shared apartments."""
    if not changes:
        return user
    with transaction.atomic():
        if "color_hex" in changes:
            apt_ids = list(
                Apartment.objects.filter(Q(owner=user) | Q(tenancies__user=user))
                .distinct()
                .values_list("pk", flat=True)
            )
            if apt_ids:
                list(Apartment.objects.select_for_update().filter(pk__in=apt_ids).order_by("pk"))
            taken = taken_colors_for(user)
            chosen = str(changes["color_hex"]).upper()
            if chosen in taken:
                raise ApiError(
                    409,
                    "color_taken",
                    f"This color is already used by {taken[chosen]}",
                )
            changes["color_hex"] = chosen
        for field, value in changes.items():
            setattr(user, field, value)
        user.save(update_fields=list(changes))  # never rewrite the session hash (password)
    return user
