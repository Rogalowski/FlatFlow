from django.conf import settings
from django.contrib.auth import login, logout
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from ninja import Router, Status
from ninja.security import django_auth

from apps.accounts import deletion, google, joining, services
from apps.accounts.models import User
from apps.accounts.schemas import (
    CodeIn,
    DeletionOut,
    DemoIn,
    DevLinkOut,
    GoogleIn,
    GoogleOut,
    GoogleSignupIn,
    GoogleStartOut,
    LinkIn,
    MeOut,
    MePatch,
    SignupIn,
    TokenIn,
    UserColorOut,
)
from apps.core.errors import ApiError
from apps.demo import services as demo

router = Router(tags=["auth"])


@router.post("/request-link/", auth=None, response={200: DevLinkOut, 204: None})
def request_link(request: HttpRequest, payload: LinkIn) -> Status[DevLinkOut | None]:
    """Mail a login link (rate limited); 204 whether the account exists or not. Only in
    development (``MAGIC_LINK_IN_RESPONSE``) 200 with the link itself for the login page, or
    ``null`` when no link was made (no active account with that address, revoked access)."""
    services.require_csrf(request)
    link = services.request_login_link(
        payload.email, services.client_ip(request), payload.challenge or ""
    )
    if settings.MAGIC_LINK_IN_RESPONSE:
        return Status(200, DevLinkOut(link=link))
    return Status(204, None)


@router.post("/verify-token/", auth=None, response=MeOut)
def verify_token(request: HttpRequest, payload: TokenIn) -> User:
    """Use up a login or invitation token and open a session; an invitation joins the apartment."""
    services.require_csrf(request)
    token = services.consume_token(payload.token)
    return _open_session(request, joining.accept(token, timezone.localdate()))


@router.post("/verify-code/", auth=None, response=MeOut)
def verify_code(request: HttpRequest, payload: CodeIn) -> User:
    """The code from the same mail instead of the link (stage 15): an app installed on a phone has
    its own session, and the link opens in the browser."""
    services.require_csrf(request)
    token = services.consume_code(payload.challenge, payload.code)
    return _open_session(request, joining.accept(token, timezone.localdate()))


def _open_session(request: HttpRequest, user: User) -> User:
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return user


@router.post("/signup/", auth=None, response={204: None})
def signup(request: HttpRequest, payload: SignupIn) -> Status[None]:
    """Owner signup, only with ALLOW_PUBLIC_SIGNUP=True; mails a login link."""
    services.require_csrf(request)
    services.signup(
        payload.email,
        payload.display_name,
        payload.preferred_language,
        services.client_ip(request),
        payload.challenge or "",
        payload.captcha,
    )
    return Status(204, None)


@router.post("/demo/", auth=None, response=MeOut)
def start_demo(request: HttpRequest, payload: DemoIn) -> User:
    """A visitor's own copy of the example apartments (stage 14, only with ``ALLOW_DEMO``) and a
    session that ends together with it."""
    services.require_csrf(request)
    if request.user.is_authenticated:
        raise ApiError(409, "already_logged_in", "Log out first")
    user = demo.start(payload.language, services.client_ip(request), timezone.now())
    _open_session(request, user)
    if user.demo is not None:
        request.session.set_expiry(user.demo.expires_at)
    return user


# --- Login with Google (stage 16) ----------------------------------------------------------------


@router.post("/google/start/", auth=None, response=GoogleStartOut)
def google_start(request: HttpRequest, response: HttpResponse) -> dict[str, str]:
    """Google's address for one attempt; the cookie ties the way back to this browser."""
    services.require_csrf(request)
    google.require_enabled()
    url, attempt = google.start()
    response.set_cookie(
        google.cookie_name(),
        attempt,
        max_age=google.ATTEMPT_AGE,
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )
    return {"url": url}


@router.post("/google/", auth=None, response=GoogleOut)
def google_login(
    request: HttpRequest, response: HttpResponse, payload: GoogleIn
) -> dict[str, object]:
    """The way back from Google: a session, or a ticket for a new account."""
    services.require_csrf(request)
    google.require_enabled()
    cookie = google.cookie_name()
    address = google.proved_address(payload.code, payload.state, request.COOKIES.get(cookie, ""))
    response.delete_cookie(cookie, samesite="Lax")
    user = google.account(address)
    if user is None:
        return {"new": {"email": address, "ticket": google.ticket(address)}}
    return {"me": _open_session(request, user)}


@router.post("/google/signup/", auth=None, response=MeOut)
def google_signup(request: HttpRequest, payload: GoogleSignupIn) -> User:
    """A new account for the address Google has just proved: no mail to wait for."""
    services.require_csrf(request)
    google.require_enabled()
    user = google.sign_up(payload.ticket, payload.display_name, payload.preferred_language)
    return _open_session(request, user)


@router.get("/me/", response=MeOut)
def me(request: HttpRequest) -> User:
    return services.current_user(request)


@router.get("/colors/", response=list[UserColorOut])
def list_colors(request: HttpRequest) -> list[dict[str, str | None]]:
    return services.color_options(services.current_user(request))


@router.patch("/me/", response=MeOut)
def update_me(request: HttpRequest, payload: MePatch) -> User:
    return services.update_profile(services.current_user(request), payload.changes())


@router.post("/logout/", auth=django_auth, response={204: None})
def logout_view(request: HttpRequest) -> Status[None]:
    """The demo ends for good: its copy goes too (also one that used up its changes, so not the
    API's own ``AccountAuth`` here)."""
    copy_id = services.current_user(request).demo_id
    logout(request)
    if copy_id is not None:
        demo.end(copy_id, timezone.now())
    return Status(204, None)


# --- Deleting the account (K6 of stage 7) ------------------------------------------------------


@router.get("/me/deletion/", response=DeletionOut)
def deletion_state(request: HttpRequest) -> dict[str, object]:
    """What has to happen before the account can be deleted (empty: nothing)."""
    found = deletion.blockers(services.current_user(request), timezone.localdate())
    return {"blockers": [{"code": b.code, "apartments": b.apartments} for b in found]}


@router.post("/me/delete-request/", response={204: None})
def delete_request(request: HttpRequest) -> Status[None]:
    """Mail the confirmation link, or 409 with the first obstacle."""
    user = services.current_user(request)
    services.refuse_demo(user)
    deletion.request_deletion(user, services.client_ip(request), timezone.localdate())
    return Status(204, None)


@router.post("/delete-account/", response={204: None})
def delete_account(request: HttpRequest, payload: TokenIn) -> Status[None]:
    """The link from the mail, in the session of the same user: anonymize and log out."""
    deletion.confirm_deletion(services.current_user(request), payload.token, timezone.localdate())
    logout(request)
    return Status(204, None)
