from typing import Annotated

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from ninja import Schema
from pydantic import AfterValidator, Field, StringConstraints

from apps.accounts.models import Language, User
from apps.apartments.access import member_apartments
from apps.core.schemas import PatchSchema


def _valid_email(value: str) -> str:
    try:
        validate_email(value)
    except DjangoValidationError as exc:
        raise ValueError("invalid e-mail address") from exc
    return value


Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, max_length=254),
    AfterValidator(_valid_email),
]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class EmailIn(Schema):
    email: Email


class TokenIn(Schema):
    token: Annotated[str, Field(min_length=1, max_length=200)]


class DevLinkOut(Schema):
    link: str | None


class SignupIn(Schema):
    email: Email
    display_name: DisplayName
    preferred_language: Language = Language.PL


class MembershipOut(Schema):
    id: int
    name: str
    is_owner: bool


class MeOut(Schema):
    id: int
    email: str
    display_name: str
    preferred_language: str
    is_staff: bool
    apartments: list[MembershipOut]
    unread_notifications: int

    @staticmethod
    def resolve_apartments(obj: User) -> list[dict[str, object]]:
        return [
            {"id": a.pk, "name": a.name, "is_owner": a.owner_id == obj.pk}
            for a in member_apartments(obj)
        ]

    @staticmethod
    def resolve_unread_notifications(obj: User) -> int:
        return obj.notifications.filter(is_read=False).count()


class MePatch(PatchSchema):
    display_name: DisplayName | None = None
    preferred_language: Language | None = None
