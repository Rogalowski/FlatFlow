"""Maintenance items: changes (in the change log), due dates, their state and the alerts (7 days
before, then at most every 14 days)."""

from datetime import date, datetime, timedelta
from functools import partial
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.access import cut_off
from apps.apartments.models import Apartment, ApartmentModule
from apps.apartments.services import residents
from apps.audit.services import Action, Module, diff, record, snapshot
from apps.core.errors import ApiError
from apps.maintenance.models import MaintenanceItem
from apps.notifications.models import Notification
from apps.notifications.services import REMINDER_HOUR, Reminders, notify

SOON = timedelta(days=7)
REPEAT = timedelta(days=14)
# Fields of an item kept in the change log
LOGGED = (
    "name",
    "last_done_date",
    "interval_days",
    "vendor_info",
    "purchase_url",
    "notify_email_enabled",
)


def next_due(item: MaintenanceItem) -> date | None:
    if item.last_done_date is None or not item.interval_days:
        return None
    return item.last_done_date + timedelta(days=item.interval_days)


def state(item: MaintenanceItem, today: date) -> str:
    """NO_SCHEDULE, OK, DUE_SOON (7 days or less) or OVERDUE."""
    due = next_due(item)
    if due is None:
        return "NO_SCHEDULE"
    if due < today:
        return "OVERDUE"
    return "DUE_SOON" if due - today <= SOON else "OK"


def get_item(apartment: Apartment, item_id: int) -> MaintenanceItem:
    item = apartment.maintenance_items.filter(pk=item_id).first()
    if item is None:
        raise ApiError(404, "not_found", "Not found")
    return item


def _log(actor: User, action: str, item: MaintenanceItem, changes: dict[str, list[Any]]) -> None:
    record(
        actor,
        Module.MAINTENANCE,
        action,
        item,
        apartment=item.apartment,
        label=item.name,
        changes=changes,
    )


def add_item(apartment: Apartment, actor: User, fields: dict[str, Any]) -> MaintenanceItem:
    with transaction.atomic():
        item = MaintenanceItem.objects.create(apartment=apartment, **fields)
        _log(actor, Action.CREATED, item, diff({}, snapshot(item, LOGGED)))
    return item


def update_item(item: MaintenanceItem, actor: User, changes: dict[str, Any]) -> MaintenanceItem:
    """A new last date starts the reminders again, as "done" does."""
    before = snapshot(item, LOGGED)
    for field, value in changes.items():
        setattr(item, field, value)
    fields = list(changes)
    if "last_done_date" in changes:
        item.last_notified_at = None
        fields.append("last_notified_at")
    with transaction.atomic():
        item.save(update_fields=fields)
        _log(actor, Action.UPDATED, item, diff(before, snapshot(item, LOGGED)))
    return item


def delete_item(item: MaintenanceItem, actor: User) -> None:
    with transaction.atomic():
        _log(actor, Action.DELETED, item, diff(snapshot(item, LOGGED), {}))
        item.delete()


def mark_done(item: MaintenanceItem, day: date, today: date, actor: User) -> MaintenanceItem:
    """'Done' by any member; the log keeps every completion with its author."""
    if day > today:
        raise ApiError(400, "invalid_dates", "A task cannot be done in the future")
    item.last_done_date = day
    item.last_notified_at = None
    with transaction.atomic():
        item.save(update_fields=["last_done_date", "last_notified_at"])
        _log(actor, Action.DONE, item, {"done_on": [None, day.isoformat()]})
    return item


def remind(now: datetime, run: Reminders) -> None:
    """From 08:00, alert the owner and the residents from 7 days before the due date until it
    is done, again at most every 14 days; by e-mail when ``notify_email_enabled``."""
    if timezone.localtime(now).hour < REMINDER_HOUR:
        return
    items = MaintenanceItem.objects.filter(apartment__owner__demo=None)
    for item in items.select_related("apartment__owner"):
        if not item.apartment.uses(ApartmentModule.MAINTENANCE):
            continue
        run.attempt(f"maintenance {item.pk}", partial(_alert, item, now))


def _alert(item: MaintenanceItem, now: datetime) -> int:
    today = timezone.localdate(now)
    due = next_due(item)
    if due is None or today < due - SOON:
        return 0
    if item.last_notified_at and timezone.localdate(item.last_notified_at) > today - REPEAT:
        return 0
    # Recorded first: a run killed halfway does not alert the same people again
    item.last_notified_at = now
    item.save(update_fields=["last_notified_at"])
    apartment = item.apartment
    people = {apartment.owner_id: apartment.owner}
    gone = cut_off(apartment)
    for tenancy in residents(apartment, today):
        if tenancy.user_id not in gone:
            people.setdefault(tenancy.user_id, tenancy.user)
    context = {
        "item": item.name,
        "due": due,
        "overdue": due < today,
        "vendor": item.vendor_info,
        "url": item.purchase_url,
    }
    for person in people.values():
        notify(
            person,
            Notification.Event.MAINTENANCE_DUE,
            context,
            apartment=apartment,
            related=item,
            action_url=f"/apartments/{apartment.pk}/maintenance",
            email=item.notify_email_enabled,
            external=item.notify_email_enabled,
            now=now,
        )
    return len(people)
