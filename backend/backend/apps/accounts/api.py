from django.conf import settings
from django.contrib.auth import login, logout
from django.http import HttpRequest
from django.utils import timezone
from ninja import Router, Status

from apps.accounts import deletion, services
from apps.accounts.models import User
from apps.accounts.schemas import (
    DeletionOut,
    DevLinkOut,
    EmailIn,
    MeOut,
    MePatch,
    SignupIn,
    TokenIn,
    UserColorOut,
)

router = Router(tags=["auth"])


@router.post("/request-link/", auth=None, response={200: DevLinkOut, 204: None})
def request_link(request: HttpRequest, payload: EmailIn) -> Status[DevLinkOut | None]:
    """Mail a login link (rate limited); 204 whether the account exists or not. Only in
    development (``MAGIC_LINK_IN_RESPONSE``) 200 with the link itself for the login page, or
    ``null`` when no link was made (no active account with that address, revoked access)."""
    services.require_csrf(request)
    link = services.request_login_link(payload.email, services.client_ip(request))
    if settings.MAGIC_LINK_IN_RESPONSE:
        return Status(200, DevLinkOut(link=link))
    return Status(204, None)


@router.post("/verify-token/", auth=None, response=MeOut)
def verify_token(request: HttpRequest, payload: TokenIn) -> User:
    """Use up a login or invitation token and open a session."""
    services.require_csrf(request)
    user = services.consume_token(payload.token)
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
        payload.last_name,
        payload.phone,
    )
    return Status(204, None)


@router.get("/me/", response=MeOut)
def me(request: HttpRequest) -> User:
    return services.current_user(request)


@router.get("/colors/", response=list[UserColorOut])
def list_colors(request: HttpRequest) -> list[dict[str, str | None]]:
    return services.color_options(services.current_user(request))


@router.patch("/me/", response=MeOut)
def update_me(request: HttpRequest, payload: MePatch) -> User:
    return services.update_profile(services.current_user(request), payload.changes())


@router.post("/logout/", response={204: None})
def logout_view(request: HttpRequest) -> Status[None]:
    logout(request)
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
    deletion.request_deletion(user, services.client_ip(request), timezone.localdate())
    return Status(204, None)


@router.post("/delete-account/", response={204: None})
def delete_account(request: HttpRequest, payload: TokenIn) -> Status[None]:
    """The link from the mail, in the session of the same user: anonymize and log out."""
    deletion.confirm_deletion(services.current_user(request), payload.token, timezone.localdate())
    logout(request)
    return Status(204, None)
