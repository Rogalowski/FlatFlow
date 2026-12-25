"""The single NinjaAPI instance: routers, the Decimal-only JSON parser and the error format.

Every error leaves the API as ``{"code": ..., "detail": ...}`` (``apps/core/errors.py``).
"""

import json
import logging
from decimal import Decimal
from typing import Annotated, Any, NoReturn, cast

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.middleware.csrf import get_token
from ninja import NinjaAPI, Schema, Status
from ninja.errors import HttpError, ValidationError
from ninja.parser import Parser
from pydantic import StringConstraints

from apps.accounts import google, turnstile
from apps.accounts.api import router as auth_router
from apps.accounts.auth import AccountAuth
from apps.accounts.contact import write_to_us
from apps.accounts.services import client_ip, current_user
from apps.apartments.api import router as apartments_router
from apps.apartments.api import transfers_router
from apps.audit.api import router as audit_router
from apps.cleaning.api import router as cleaning_router
from apps.core.errors import error_code
from apps.expenses.api import router as expenses_router
from apps.maintenance.api import router as maintenance_router
from apps.notifications.api import router as notifications_router
from apps.reports.api import router as reports_router
from apps.usage.api import router as usage_router
from apps.utilities.api import router as utilities_router
from apps.waste.api import router as waste_router

logger = logging.getLogger(__name__)
# Refusals that say nothing about the visitor: switched off, or a button of the demo; a refused
# CSRF check Django logs itself
NOT_SUSPICIOUS = {
    "csrf_failed",
    "demo_unavailable",
    "demo_disabled",
    "signup_disabled",
    "google_disabled",
    "google_no_account",
    "google_unconfirmed",
}


def _reject_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} is not a number")


class DecimalParser(Parser):
    """JSON body parser that reads every non-integer number as ``Decimal``, never ``float``.

    ``NaN`` / ``Infinity`` are refused: Ninja answers 400 ``bad_request``.
    """

    def parse_body(self, request: HttpRequest) -> dict[str, Any]:
        data = json.loads(request.body, parse_float=Decimal, parse_constant=_reject_constant)
        return cast(dict[str, Any], data)


api = NinjaAPI(
    title="FlatFlow API",  # fixed, not APP_NAME: the exported schema must not depend on .env
    version="1",
    auth=AccountAuth(),
    parser=DecimalParser(),
    urls_namespace="api",
    docs_url="/docs" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
)
api.add_router("/auth", auth_router)
# Before "apartments": its /apartments/{apartment_id}/ (str converter) would also take
# /apartments/overview/ (stage 8)
api.add_router("/", reports_router)
api.add_router("/apartments", apartments_router)
api.add_router("/ownership-transfers", transfers_router)
# Full paths: /apartments/{id}/utilities/..., /tenancies/{id}/exclusions/, /shares/, /payments/
api.add_router("/", utilities_router)
api.add_router("/", expenses_router)
api.add_router("/", cleaning_router)
api.add_router("/", maintenance_router)
api.add_router("/", waste_router)
api.add_router("/", audit_router)
api.add_router("/notifications", notifications_router)
api.add_router("/usage", usage_router)


def _log_refusal(request: HttpRequest, status: int, code: str) -> None:
    """Somebody trying other people's ids or functions leaves a trace, which ``watch_log`` counts.
    The route, not the path: nothing of the visitor's own gets into the log."""
    if status in (403, 404) and code not in NOT_SUSPICIOUS:
        route = request.resolver_match.route if request.resolver_match else ""
        user = getattr(request.user, "pk", None)
        logger.warning("Security: refused %s %s (%s) to user %s", request.method, route, code, user)


@api.exception_handler(HttpError)
def on_http_error(request: HttpRequest, exc: HttpError) -> HttpResponse:
    body = {"code": error_code(exc), "detail": exc.message}
    _log_refusal(request, exc.status_code, body["code"])
    return api.create_response(request, body, status=exc.status_code)


@api.exception_handler(ValidationError)
def on_validation_error(request: HttpRequest, exc: ValidationError) -> HttpResponse:
    body = {"code": "validation_error", "detail": exc.errors}
    return api.create_response(request, body, status=422)


@api.exception_handler(Http404)
def on_not_found(request: HttpRequest, exc: Http404) -> HttpResponse:
    _log_refusal(request, 404, "not_found")
    return api.create_response(request, {"code": "not_found", "detail": "Not found"}, status=404)


class ConfigOut(Schema):
    app_name: str
    allow_public_signup: bool
    allow_demo: bool
    google_login: bool
    turnstile_site_key: str
    languages: list[str]
    donate_url: str
    contact_email: str


class ContactIn(Schema):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


@api.get("/config/", auth=None, response=ConfigOut)
def public_config(request: HttpRequest) -> dict[str, Any]:
    """Public settings for the SPA; also sets the CSRF cookie it sends back as X-CSRFToken."""
    get_token(request)
    return {
        "app_name": settings.APP_NAME,
        "allow_public_signup": settings.ALLOW_PUBLIC_SIGNUP,
        "allow_demo": settings.ALLOW_DEMO,
        "google_login": google.enabled(),
        "turnstile_site_key": turnstile.site_key(),
        "languages": [code for code, _ in settings.LANGUAGES],
        "donate_url": settings.DONATE_URL,
        "contact_email": settings.CONTACT_EMAIL,
    }


@api.post("/contact/", response={204: None}, tags=["config"])
def contact(request: HttpRequest, payload: ContactIn) -> Status[None]:
    """A problem, an idea or a question to the people who run the service."""
    write_to_us(current_user(request), payload.message, client_ip(request))
    return Status(204, None)
