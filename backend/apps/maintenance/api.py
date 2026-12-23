"""Maintenance items (``/api/apartments/{id}/maintenance/``)."""

from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from ninja import Router, Status

from apps.accounts.services import current_user
from apps.apartments.access import get_membership, require_manager
from apps.apartments.models import ApartmentModule
from apps.maintenance import services
from apps.maintenance.models import MaintenanceItem
from apps.maintenance.schemas import ItemIn, ItemOut, ItemPatch, MarkDoneIn

router = Router(tags=["maintenance"])
PART = ApartmentModule.MAINTENANCE  # what a manager needs to change anything here
BASE = "/apartments/{apartment_id}/maintenance"


@router.get(BASE + "/", response=list[ItemOut])
def list_items(request: HttpRequest, apartment_id: int) -> QuerySet[MaintenanceItem]:
    return get_membership(current_user(request), apartment_id).apartment.maintenance_items.all()


@router.post(BASE + "/", response={201: ItemOut})
def create_item(
    request: HttpRequest, apartment_id: int, payload: ItemIn
) -> Status[MaintenanceItem]:
    user = current_user(request)
    apartment = require_manager(user, apartment_id, PART)
    fields = payload.model_dump()
    fields["purchase_url"] = str(fields["purchase_url"] or "")
    return Status(201, services.add_item(apartment, user, fields))


@router.patch(BASE + "/{item_id}/", response=ItemOut)
def update_item(
    request: HttpRequest, apartment_id: int, item_id: int, payload: ItemPatch
) -> MaintenanceItem:
    user = current_user(request)
    item = services.get_item(require_manager(user, apartment_id, PART), item_id)
    changes = payload.changes()
    if "purchase_url" in changes:
        changes["purchase_url"] = str(changes["purchase_url"] or "")
    return services.update_item(item, user, changes)


@router.delete(BASE + "/{item_id}/", response={204: None})
def delete_item(request: HttpRequest, apartment_id: int, item_id: int) -> Status[None]:
    user = current_user(request)
    services.delete_item(
        services.get_item(require_manager(user, apartment_id, PART), item_id), user
    )
    return Status(204, None)


@router.post(BASE + "/{item_id}/mark-done/", response=ItemOut)
def mark_done(
    request: HttpRequest, apartment_id: int, item_id: int, payload: MarkDoneIn
) -> MaintenanceItem:
    """'Done today' - any member (spec: a tenant marks the water filter change)."""
    user = current_user(request)
    apartment = get_membership(user, apartment_id).apartment
    item = services.get_item(apartment, item_id)
    today = timezone.localdate()
    return services.mark_done(item, payload.done_on or today, today, user)
