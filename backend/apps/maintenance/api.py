"""Maintenance items (``/api/apartments/{id}/maintenance/``)."""

from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from ninja import Router, Status

from apps.accounts.services import current_user
from apps.apartments.access import get_membership, require_owner
from apps.maintenance import services
from apps.maintenance.models import MaintenanceItem
from apps.maintenance.schemas import ItemIn, ItemOut, ItemPatch, MarkDoneIn

router = Router(tags=["maintenance"])
BASE = "/apartments/{apartment_id}/maintenance"


@router.get(BASE + "/", response=list[ItemOut])
def list_items(request: HttpRequest, apartment_id: int) -> QuerySet[MaintenanceItem]:
    return get_membership(current_user(request), apartment_id).apartment.maintenance_items.all()


@router.post(BASE + "/", response={201: ItemOut})
def create_item(
    request: HttpRequest, apartment_id: int, payload: ItemIn
) -> Status[MaintenanceItem]:
    apartment = require_owner(current_user(request), apartment_id)
    fields = payload.model_dump()
    fields["purchase_url"] = str(fields["purchase_url"] or "")
    return Status(201, MaintenanceItem.objects.create(apartment=apartment, **fields))


@router.patch(BASE + "/{item_id}/", response=ItemOut)
def update_item(
    request: HttpRequest, apartment_id: int, item_id: int, payload: ItemPatch
) -> MaintenanceItem:
    item = services.get_item(require_owner(current_user(request), apartment_id), item_id)
    changes = payload.changes()
    if "purchase_url" in changes:
        changes["purchase_url"] = str(changes["purchase_url"] or "")
    for field, value in changes.items():
        setattr(item, field, value)
    item.save(update_fields=list(changes))
    return item


@router.delete(BASE + "/{item_id}/", response={204: None})
def delete_item(request: HttpRequest, apartment_id: int, item_id: int) -> Status[None]:
    services.get_item(require_owner(current_user(request), apartment_id), item_id).delete()
    return Status(204, None)


@router.post(BASE + "/{item_id}/mark-done/", response=ItemOut)
def mark_done(
    request: HttpRequest, apartment_id: int, item_id: int, payload: MarkDoneIn
) -> MaintenanceItem:
    """'Done today' - any member (spec: a tenant marks the water filter change)."""
    apartment = get_membership(current_user(request), apartment_id).apartment
    item = services.get_item(apartment, item_id)
    today = timezone.localdate()
    return services.mark_done(item, payload.done_on or today, today)
