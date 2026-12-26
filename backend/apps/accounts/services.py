"""Magic Link flow: tokens, rate limit, link mails (PL/EN), sessions and request helpers."""

import hashlib
import json
import logging
import secrets
from contextlib import suppress
from datetime import timedelta
from ipaddress import IPv6Address, ip_address, ip_network
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import F, QuerySet
from django.http import HttpRequest
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.text import slugify
from ninja.utils import check_csrf

from apps.accounts import turnstile
from apps.accounts.colors import USER_COLOR_PALETTE, taken_colors_for
from apps.accounts.models import InvitationSent, LinkRequest, MagicLoginToken, User
from apps.apartments.access import is_locked_out, member_apartments
from apps.apartments.models import Apartment, Tenancy
from apps.core.errors import ApiError

if TYPE_CHECKING:
    from apps.demo.models import DemoCopy

logger = logging.getLogger(__name__)
# Tokens that open a session; ``DELETE`` only confirms deleting the account (K6 of stage 7)
LOGIN_PURPOSES = (MagicLoginToken.Purpose.LOGIN, MagicLoginToken.Purpose.INVITE)
# The code beside the link (F2 of stage 15): five tries of 100 million codes a mail, so to hit one
# blindly takes some 20 million mails from our server
CODE_DIGITS = 8
CODE_TRIES = 5
INVITATIONS_PER_DAY = 20
SIGNUPS_PER_WINDOW = 20  # on the whole server, in the 10 minutes of the other limits
UNCONFIRMED_ACCOUNT_TTL = timedelta(days=180)  # the privacy policy says six months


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
    """Client address behind ``NUM_PROXIES`` reverse proxies (each appends to X-Forwarded-For).
    Whoever reaches the app past them writes the header himself: only an address counts."""
    proxies: int = settings.NUM_PROXIES
    forwarded = [
        part.strip()
        for part in str(request.META.get("HTTP_X_FORWARDED_FOR", "")).split(",")
        if part.strip()
    ]
    if proxies and len(forwarded) >= proxies:
        with suppress(ValueError):
            return str(ip_address(forwarded[-proxies].partition("%")[0]))
    return str(request.META.get("REMOTE_ADDR", ""))


def network_of(ip: str) -> str:
    """The address, or the /64 of an IPv6 one: one visitor has all of it."""
    try:
        address = ip_address(ip)
    except ValueError:
        return ip[:45]
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped:  # "::ffff:203.0.113.7": all of them share one /64
            return str(address.ipv4_mapped)
        return str(ip_network((address, 64), strict=False).network_address)
    return str(address)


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


def count_invitation(owner: User) -> None:
    """Record an invitation mailed for ``owner``, or raise 429 over the daily limit: with public
    signup anybody could write to strangers through our server. Inside a transaction."""
    User.objects.select_for_update().filter(pk=owner.pk).first()
    since = timezone.now() - timedelta(days=1)
    sent = InvitationSent.objects.filter(owner=owner, created_at__gte=since).count()
    if sent >= INVITATIONS_PER_DAY:
        logger.warning("Security: daily invitation limit hit by user %s", owner.pk)
        raise ApiError(429, "invite_limit", "Too many invitations today")
    InvitationSent.objects.create(owner=owner)


def create_person(
    display_name: str,
    language: str,
    demo: DemoCopy | None = None,
    *,
    has_account: bool = False,
    last_name: str = "",
    phone: str = "",
    invited_email: str = "",
) -> User:
    """Somebody without an account (a child in a family, D5 of stage 13): a name with a reserved
    address, to which no mail goes; login and sign-up leave them out. With ``invited_email`` a
    person who has not accepted the invitation yet. With ``demo`` a person of that copy, also one
    shown as having an account."""
    return User.objects.create_user(
        f"person-{uuid4().hex}@no-account.invalid" if demo is None else demo_email(display_name),
        display_name=display_name,
        preferred_language=language,
        last_name=last_name,
        phone=phone,
        has_account=has_account,
        invited_email=invited_email,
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
    user.invited_email = ""
    try:
        with transaction.atomic():
            user.save(update_fields=["email", "has_account", "invited_email"])
            user.notifications.all().delete()
    except IntegrityError as exc:
        raise ApiError(409, "email_taken", "The address already has an account") from exc


def send_link(
    user: User, purpose: str, apartment: Apartment | None = None, challenge: str = ""
) -> str:
    """Create a one-time token and mail its link to the user, in the user's language; returns
    the link. ``DELETE``: the confirmation of deleting the account (its own page and mail).
    ``challenge``: the secret of a page that can take a code; the mail then has one too."""
    address = user.mail_address
    refuse_demo(user)
    raw = secrets.token_urlsafe(32)
    code = _new_code() if challenge else ""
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
        address=address,
        user=user,
        purpose=purpose,
        apartment=apartment,
        challenge_hash=sha256(challenge) if challenge else "",
        code_hash=sha256(f"{challenge}:{code}") if challenge else "",
        expires_at=timezone.now() + ttl,
    )
    _mail(user, template, {"apartment": apartment, "link": link, "code": code})
    if settings.DEBUG:
        # The console mail is quoted-printable (the token is mangled there): print it plainly
        logger.info("Magic link (%s) for %s: %s", purpose, address, link)
    return link


def _new_code() -> str:
    return f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}}"


def _mail(user: User, template: str, context: dict[str, Any]) -> None:
    """Mail ``accounts/email/<template>`` (first line = subject) in the user's language."""
    code = context["code"]
    text = render_to_string(
        f"accounts/email/{template}.{user.preferred_language}.txt",
        {
            "app_name": settings.APP_NAME,
            "user": user,
            "ttl_minutes": settings.MAGIC_LINK_LOGIN_TTL_MINUTES,
            "ttl_hours": settings.MAGIC_LINK_INVITE_TTL_HOURS,
            **context,
            "code": f"{code[:4]} {code[4:]}" if code else "",
        },
    )
    subject, body = text.split("\n", 1)
    send_mail(" ".join(subject.split()), body.strip() + "\n", None, [user.mail_address])


def _approval(purpose: str, user: User, apartment: Apartment, subject: list[str]) -> str:
    """Ties a code to its owner, apartment and exactly this ``subject``: it approves nothing else.
    Made with the key of the server, so the hashes in the database do not help to guess a code."""
    text = json.dumps([user.pk, apartment.pk, *subject])
    return salted_hmac(f"accounts.approval.{purpose}", text, algorithm="sha256").hexdigest()


def send_approval_code(
    user: User,
    apartment: Apartment,
    purpose: str,
    subject: list[str],
    template: str,
    context: dict[str, Any],
) -> None:
    """Mail the owner the code that approves ``subject``; one sent for the same purpose and
    apartment before stops working. The mail must show the whole subject, each value on one line,
    and does not greet by name: what somebody else typed must not look like our own words."""
    refuse_demo(user)
    challenge, code = _approval(purpose, user, apartment, subject), _new_code()
    user.magic_tokens.filter(purpose=purpose, apartment=apartment, used_at=None).delete()
    MagicLoginToken.objects.create(
        token_hash=sha256(secrets.token_urlsafe(32)),  # no link: nobody knows this token
        address=user.mail_address,
        user=user,
        purpose=purpose,
        apartment=apartment,
        challenge_hash=sha256(challenge),
        code_hash=sha256(f"{challenge}:{code}"),
        expires_at=timezone.now() + timedelta(minutes=settings.MAGIC_LINK_LOGIN_TTL_MINUTES),
    )
    name = " ".join(apartment.name.split())
    _mail(user, template, {"code": code, "apartment_name": name, **context})


def use_approval_code(
    user: User, apartment: Apartment, purpose: str, subject: list[str], code: str
) -> None:
    """Use the code up, or 400. Never inside a transaction: undone, a wrong try would not count."""
    consume_code(_approval(purpose, user, apartment, subject), code, (purpose,))


def may_log_in(user: User) -> bool:
    """Before a link or a code is mailed, and before Google opens a session."""
    return user.is_active and user.has_account and user.demo_id is None and not is_locked_out(user)


def request_login_link(email: str, ip: str, challenge: str = "") -> str | None:
    """Mail a login link if the account exists and may log in; the caller cannot tell which.
    An address without an account gets its newest waiting invitation again, once no link in it
    works any more: the text is the owner's, and this way anybody could send it. Returns the
    link only with ``MAGIC_LINK_IN_RESPONSE`` (development)."""
    check_rate_limit(email, ip)
    link = None
    user = User.objects.filter(email=email).first()
    if user is None:
        links = MagicLoginToken.objects.filter(
            address=email, used_at=None, expires_at__gt=timezone.now()
        )
        waiting = Tenancy.objects.filter(
            user__invited_email=email, user__has_account=False, access_revoked=False
        ).exclude(user__in=links.values("user"))
        waiting = waiting.exclude(status=Tenancy.Status.ARCHIVED)  # as in ``invite``
        stay = waiting.select_related("user", "apartment__owner").order_by("-pk").first()
        if stay is not None:
            link = send_link(stay.user, MagicLoginToken.Purpose.INVITE, stay.apartment, challenge)
    elif may_log_in(user):
        link = send_link(user, MagicLoginToken.Purpose.LOGIN, challenge=challenge)
    return link if settings.MAGIC_LINK_IN_RESPONSE else None


def unconfirmed_accounts() -> QuerySet[User]:
    """Accounts nobody has ever logged in to (the sign-up form, an offered apartment): the address
    may be somebody else's. Without those with a stay or an apartment (the seeds) and those of
    the administrators."""
    return User.objects.filter(
        last_login=None,
        is_active=True,
        is_staff=False,
        is_superuser=False,
        has_account=True,
        demo=None,
        tenancies=None,
        owned_apartments=None,
    )


def signup(
    email: str, display_name: str, language: str, ip: str, challenge: str = "", captcha: str = ""
) -> None:
    """Public signup (``ALLOW_PUBLIC_SIGNUP``): new account if needed, then a login link. The
    caller does not prove he owns the address, so an existing account is never changed, only one
    nobody has confirmed yet: the name in it may be somebody else's joke."""
    if not settings.ALLOW_PUBLIC_SIGNUP:
        raise ApiError(403, "signup_disabled", "Public signup is disabled")
    check_rate_limit(email, ip)  # first: one address cannot keep the workers asking Cloudflare
    turnstile.require_person(captcha)
    # Whatever address the requests claim to come from. Attempts, not accounts made: otherwise the
    # limit would tell whether an e-mail had one
    attempts = LinkRequest.objects.filter(email_hash=sha256("signup"))
    if attempts.count() >= SIGNUPS_PER_WINDOW:  # ``check_rate_limit`` has just pruned the old ones
        logger.warning("Security: sign-up limit of the server hit from %s", ip)
        raise ApiError(429, "rate_limited", "Too many new accounts, try again later")
    LinkRequest.objects.create(email_hash=sha256("signup"), ip="")
    unconfirmed_accounts().filter(email=email).update(
        display_name=display_name, preferred_language=language
    )
    user = User.objects.filter(email=email).first() or User.objects.create_user(
        email, display_name=display_name, preferred_language=language
    )
    if may_log_in(user):
        send_link(user, MagicLoginToken.Purpose.LOGIN, challenge=challenge)


def consume_token(
    raw: str, purposes: tuple[str, ...] = LOGIN_PURPOSES, user: User | None = None
) -> MagicLoginToken:
    """Use up a valid token of one of ``purposes`` and return it (a deletion link never logs in, a
    login link never deletes). With ``user`` a token of anybody else is refused
    without being used up."""
    now = timezone.now()
    refusal = ApiError(400, "invalid_token", "The link is invalid or has expired")
    tokens = MagicLoginToken.objects.select_related("user").filter(
        token_hash=sha256(raw), purpose__in=purposes
    )
    if user is not None:
        tokens = tokens.filter(user=user)
    token = tokens.first()
    if token is None or token.used_at is not None or token.expires_at <= now:
        logger.warning("Security: unknown, used or expired link token (%s)", "/".join(purposes))
        raise refusal
    return _use(token, refusal)


def consume_code(
    challenge: str, code: str, purposes: tuple[str, ...] = LOGIN_PURPOSES
) -> MagicLoginToken:
    """Use up the token whose mail had this code, on the page that asked for the mail: nobody else
    knows its ``challenge``, so nobody else can use up the tries. One answer to every refusal, also
    when no mail was sent: it must not tell whether the address has an account. As with a link, a
    code of another purpose is refused."""
    now = timezone.now()
    kind = "login" if purposes == LOGIN_PURPOSES else "approval"
    refusal = ApiError(400, "invalid_code", "The code is wrong, used or has expired")
    tokens = MagicLoginToken.objects.filter(
        challenge_hash=sha256(challenge),
        purpose__in=purposes,
        used_at=None,
        expires_at__gt=now,
        # An invitation link lives for a day, its code does not
        created_at__gt=now - timedelta(minutes=settings.MAGIC_LINK_LOGIN_TTL_MINUTES),
    )
    token = tokens.select_related("user").order_by("-pk").first()
    # The try is counted before the comparison: requests sent at once get no more of them
    if token is None or not tokens.filter(pk=token.pk, code_tries__lt=CODE_TRIES).update(
        code_tries=F("code_tries") + 1
    ):
        logger.warning("Security: %s code without a mail waiting for it", kind)
        raise refusal
    if not constant_time_compare(token.code_hash, sha256(f"{challenge}:{code}")):
        logger.warning("Security: wrong %s code for user %s", kind, token.user_id)
        raise refusal
    return _use(token, refusal)


def _use(token: MagicLoginToken, refusal: ApiError) -> MagicLoginToken:
    """Mark a valid token as used and return it, unless its user may not log in any more."""
    # Conditional update: of two concurrent requests with the same token only one wins
    unused = MagicLoginToken.objects.filter(pk=token.pk, used_at__isnull=True)
    if not unused.update(used_at=timezone.now()):
        raise refusal
    if not token.user.is_active or token.user.mail_address != token.address:
        logger.warning("Security: link token of the inactive or changed user %s", token.user_id)
        raise refusal
    if is_locked_out(token.user):
        logger.warning("Security: link token of the cut-off user %s", token.user_id)
        raise ApiError(403, "access_revoked", "Access to the apartment has been revoked")
    return token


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
            apt_ids = [apartment.pk for apartment in member_apartments(user)]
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
