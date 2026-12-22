"""How a person is named to others (K8 of stage 7): the first name; a deleted account keeps it
with "(deleted user)" in the reader's language."""

from typing import Any

from django.conf import settings

from apps.accounts.models import User

REMOVED = {"pl": "usunięty użytkownik", "en": "deleted user"}


def person_name(user: User, language: str) -> str:
    if user.removed_at is None:
        return user.display_name
    return f"{user.display_name} ({REMOVED.get(language, REMOVED['pl'])})"


def viewer_language(context: dict[str, Any] | None) -> str:
    """The language of the request's user in a schema resolver (default: the site's)."""
    request = (context or {}).get("request")
    language = getattr(getattr(request, "user", None), "preferred_language", None)
    return str(language or settings.LANGUAGE_CODE)
