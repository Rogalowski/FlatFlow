"""The change log of an apartment (``/api/apartments/{id}/audit/``), for every member."""

from django.db.models import QuerySet
from django.http import HttpRequest
from ninja import Router

from apps.accounts.services import current_user
from apps.apartments.access import get_membership
from apps.audit.models import AuditEntry
from apps.audit.schemas import AuditOut
from apps.core.pagination import newest_first

router = Router(tags=["audit"])


@router.get("/apartments/{apartment_id}/audit/", response=list[AuditOut])
@newest_first()
def list_entries(
    request: HttpRequest,
    apartment_id: int,
    module: AuditEntry.Module | None = None,
    object_id: int | None = None,
    action: AuditEntry.Action | None = None,
) -> QuerySet[AuditEntry]:
    """Newest first, in pages; ``module`` / ``object_id`` / ``action`` narrow it down (the
    maintenance card shows the ``DONE`` entries of its item)."""
    apartment = get_membership(current_user(request), apartment_id).apartment
    entries = apartment.audit_entries.select_related("actor")
    if module:
        entries = entries.filter(module=module)
    if object_id is not None:
        entries = entries.filter(object_id=object_id)
    if action:
        entries = entries.filter(action=action)
    return entries
