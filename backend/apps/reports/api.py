"""Reports and the dashboard of an apartment, for every member (stage 8)."""

from typing import Annotated, Any

from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from ninja import Router
from pydantic import Field

from apps.accounts.models import Language
from apps.accounts.services import current_user
from apps.apartments.access import get_membership
from apps.reports import dashboard, report_pdf, services
from apps.reports.schemas import ApartmentCardOut, DashboardOut

router = Router(tags=["reports"])

Year = Annotated[int, Field(ge=2000, le=2100)]
Month = Annotated[int, Field(ge=1, le=12)]


@router.get("/apartments/overview/", response=list[ApartmentCardOut])
def overview(request: HttpRequest) -> list[dict[str, Any]]:
    """The user's apartments for the switcher (R11): role, residents, amount, next cleaning."""
    return dashboard.overview(current_user(request), timezone.localdate())


@router.get("/apartments/{apartment_id}/dashboard/", response=DashboardOut)
def apartment_dashboard(request: HttpRequest, apartment_id: int) -> dict[str, Any]:
    """Everything the dashboard shows, in one request (R10)."""
    user = current_user(request)
    return dashboard.dashboard(get_membership(user, apartment_id), user, timezone.localdate())


@router.get("/apartments/{apartment_id}/reports/pdf/", response={200: None})
def report(
    request: HttpRequest,
    apartment_id: int,
    year: Year,
    month: Month | None = None,
    scope: services.Scope = "all",
    lang: Language | None = None,
) -> HttpResponse:
    """A month (``month``) or the whole ``year``: utilities, purchases or both, in ``lang``
    (default: the user's language); exactly what the user sees in the app (R4 of stage 8)."""
    user = current_user(request)
    membership = get_membership(user, apartment_id)
    data = services.build(membership, user, year, month, scope)
    language = lang or user.preferred_language
    document = report_pdf.content(data, language, timezone.localdate())
    response = HttpResponse(report_pdf.render(document), content_type="application/pdf")
    name = report_pdf.filename(data, language)
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response
