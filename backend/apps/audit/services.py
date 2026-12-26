"""Writing the change log: ``snapshot`` before a change, ``record`` after it (same transaction).

Only modules every member may see go here (purchases, maintenance): the log is readable by
every member of the apartment.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from django.db.models import DecimalField, Model
from django.utils import formats, timezone

from apps.accounts.models import User
from apps.accounts.naming import person_name
from apps.apartments.models import Apartment
from apps.audit.models import AuditEntry
from apps.notifications.services import notify_members

Action = AuditEntry.Action
Module = AuditEntry.Module


def _plain(value: Any) -> Any:
    """A JSON value: Decimal and dates as strings (never float), the rest as it is."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def snapshot(obj: Model, fields: tuple[str, ...]) -> dict[str, Any]:
    """The logged fields as JSON values; Decimal at the field's places (``12.5`` = ``12.50``:
    no false change between a request value and the stored one)."""
    values: dict[str, Any] = {}
    for name in fields:
        value = getattr(obj, name)
        field = obj._meta.get_field(name)
        if isinstance(value, Decimal) and isinstance(field, DecimalField):
            value = value.quantize(Decimal(1).scaleb(-(field.decimal_places or 0)))
        values[name] = _plain(value)
    return values


def diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[Any]]:
    """``{field: [old, new]}`` of the fields that differ (``{}`` = created, ``after`` = {}:
    deleted); a field empty on both sides (``None`` / ``""``) is not a change."""
    fields = list(dict.fromkeys([*before, *after]))
    return {
        field: [before.get(field), after.get(field)]
        for field in fields
        if before.get(field) != after.get(field)
        and not (before.get(field) in EMPTY and after.get(field) in EMPTY)
    }


EMPTY = (None, "")


def record(
    actor: User | None,
    module: str,
    action: str,
    obj: Model,
    *,
    apartment: Apartment,
    label: str,
    changes: dict[str, list[Any]],
    notify_others: bool = True,
) -> AuditEntry | None:
    """Log one change (an update that changed nothing is not logged) and, with
    ``notify_others``, tell the other members In-App (``ACTIVITY``, G5 of stage 6). Without an
    ``actor`` (the app itself) nobody is told here."""
    if action == Action.UPDATED and not changes:
        return None
    entry = AuditEntry.objects.create(
        apartment=apartment,
        actor=actor,
        module=module,
        action=action,
        object_type=obj._meta.label_lower,
        object_id=obj.pk,
        object_label=label[:200],
        changes=changes,
    )
    if notify_others and actor is not None:
        names = _names(changes)
        notify_members(
            apartment,
            actor,
            f"{module}_{action}",
            lambda language: {
                "label": label,
                "details": describe(changes, action, language, names),
            },
            day=timezone.localdate(),
            related=obj,
            action_url=URLS[module].format(apartment=apartment.pk),
        )
    return entry


URLS: dict[str, str] = {
    Module.EXPENSES: "/apartments/{apartment}/expenses",
    Module.MAINTENANCE: "/apartments/{apartment}/maintenance",
}
# Fields holding a user id: the log names them when read (a renamed or removed account shows
# its current name)
PERSON_FIELDS = frozenset({"paid_by_id"})
DATE_FIELDS = frozenset({"expense_date", "last_done_date", "done_on"})
DASH = "\N{EN DASH}"

TEXT: dict[str, dict[str, str]] = {
    "pl": {
        "expense_date": "Data",
        "amount": "Kwota",
        "description": "Opis",
        "paid_by_id": "Kto zapłacił",
        "billing_year": "Rok",
        "entry_type": "Rodzaj",
        "name": "Nazwa",
        "last_done_date": "Ostatnio wykonano",
        "interval_days": "Co ile dni",
        "vendor_info": "Serwisant / kontakt",
        "purchase_url": "Link do zakupu",
        "notify_email_enabled": "Przypomnienia e-mailem",
        "done_on": "Data wykonania",
        "PURCHASE": "Zakup",
        "JOIN_EQUALIZATION": "Wyrównanie startowe",
        "YEAR_ROLLOVER": "Przeniesienie z roku",
        "ADJUSTMENT": "Korekta",
        "yes": "tak",
        "no": "nie",
        "currency": "zł",
    },
    "en": {
        "expense_date": "Date",
        "amount": "Amount",
        "description": "Description",
        "paid_by_id": "Paid by",
        "billing_year": "Year",
        "entry_type": "Kind",
        "name": "Name",
        "last_done_date": "Last done",
        "interval_days": "Interval (days)",
        "vendor_info": "Service / contact",
        "purchase_url": "Where to buy",
        "notify_email_enabled": "E-mail reminders",
        "done_on": "Done on",
        "PURCHASE": "Purchase",
        "JOIN_EQUALIZATION": "Join equalization",
        "YEAR_ROLLOVER": "Carried over from the year",
        "ADJUSTMENT": "Adjustment",
        "yes": "yes",
        "no": "no",
        "currency": "PLN",
    },
}


def _names(changes: dict[str, list[Any]]) -> dict[int, User]:
    ids = {
        value
        for field, values in changes.items()
        if field in PERSON_FIELDS
        for value in values
        if isinstance(value, int)
    }
    return User.objects.in_bulk(ids) if ids else {}


def _value(
    field: str, value: Any, text: dict[str, str], names: dict[int, User], language: str
) -> str:
    if value is None or value == "":
        return DASH
    if field == "amount":
        amount = formats.number_format(Decimal(value), 2, use_l10n=True, force_grouping=True)
        return f"{amount} {text['currency']}"
    if field in DATE_FIELDS:
        return f"{date.fromisoformat(value):%d.%m.%Y}"
    if field in PERSON_FIELDS:
        person = names.get(value)
        return person_name(person, language) if person else "?"
    if isinstance(value, bool):
        return text["yes"] if value else text["no"]
    if field == "entry_type":
        return text.get(value, str(value))
    return str(value)


def describe(
    changes: dict[str, list[Any]], action: str, language: str, names: dict[int, User]
) -> str:
    """The changes as lines in ``language`` (inside its ``translation.override``): created or
    done -> the new value, deleted -> the old one, else old -> new."""
    text = TEXT.get(language, TEXT["pl"])
    lines = []
    for field, (before, after) in changes.items():
        old, new = (_value(field, v, text, names, language) for v in (before, after))
        if action in (Action.CREATED, Action.DONE):
            shown = new
        elif action == Action.DELETED:
            shown = old
        else:
            shown = f"{old} → {new}"
        lines.append(f"{text.get(field, field)}: {shown}")
    return "\n".join(lines)
