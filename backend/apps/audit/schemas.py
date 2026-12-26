from datetime import datetime
from typing import Any

from django.conf import settings
from django.db.models import Q
from ninja import Schema

from apps.accounts.models import User
from apps.accounts.naming import person_name, viewer_language
from apps.audit.models import AuditEntry
from apps.audit.services import PERSON_FIELDS


def _people(entry: AuditEntry, context: dict[str, Any]) -> dict[int, str]:
    """Names of everybody linked to the entry's apartment, once per request (a page), in the
    reader's language (a deleted account is marked)."""
    request = context["request"]
    cache: dict[int, dict[int, str]] = request.__dict__.setdefault("_audit_people", {})
    if entry.apartment_id not in cache:
        users = User.objects.filter(
            Q(owned_apartments=entry.apartment_id) | Q(tenancies__apartment=entry.apartment_id)
        ).distinct()
        language = viewer_language(context)
        cache[entry.apartment_id] = {u.pk: person_name(u, language) for u in users}
    return cache[entry.apartment_id]


class AuditOut(Schema):
    """One change; ``people`` names the user ids in ``changes`` (e.g. ``paid_by_id``). Without an
    ``actor_id`` the app itself made it, under its own name."""

    id: int
    module: str
    action: str
    object_type: str
    object_id: int
    object_label: str
    changes: dict[str, list[Any]]
    people: dict[str, str]
    actor_id: int | None
    actor_name: str
    actor_color: str
    created_at: datetime

    @staticmethod
    def resolve_people(obj: AuditEntry, context: dict[str, Any]) -> dict[str, str]:
        ids = {
            value
            for field, values in obj.changes.items()
            if field in PERSON_FIELDS
            for value in values
            if isinstance(value, int)
        }
        if not ids:
            return {}
        names = _people(obj, context)
        return {str(i): names.get(i, "?") for i in sorted(ids)}

    @staticmethod
    def resolve_actor_name(obj: AuditEntry, context: dict[str, Any]) -> str:
        if obj.actor is None:
            return str(settings.APP_NAME)
        return person_name(obj.actor, viewer_language(context))

    @staticmethod
    def resolve_actor_color(obj: AuditEntry) -> str:
        return obj.actor.color_hex if obj.actor else ""
