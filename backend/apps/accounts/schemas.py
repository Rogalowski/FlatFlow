import re
from datetime import datetime
from typing import Annotated

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from ninja import Schema
from pydantic import AfterValidator, Field, StringConstraints

from apps.accounts.colors import USER_COLOR_SET
from apps.accounts.models import Language, User
from apps.apartments.access import managed_parts, may_create_apartment, member_apartments
from apps.apartments.models import ApartmentKind, ApartmentModule
from apps.core.schemas import PatchSchema


def _valid_palette_color(value: str) -> str:
    normalized = value.strip().upper()
    if normalized not in USER_COLOR_SET:
        raise ValueError("choose a color from the available palette")
    return normalized


def _valid_email(value: str) -> str:
    try:
        validate_email(value)
    except DjangoValidationError as exc:
        raise ValueError("invalid e-mail address") from exc
    return value


PHONE = re.compile(r"^\+[1-9]\d{7,14}$")


def _valid_phone(value: str) -> str:
    """International format (E.164: ``+48123456789``); spaces, dashes and brackets dropped."""
    compact = re.sub(r"[\s\-().]", "", value)
    if compact.startswith("00"):
        compact = "+" + compact[2:]
    if not PHONE.match(compact):
        raise ValueError("phone in international format, e.g. +48 600 100 200")
    return compact


Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, max_length=254),
    AfterValidator(_valid_email),
]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
LastName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Phone = Annotated[str, StringConstraints(max_length=30), AfterValidator(_valid_phone)]
Challenge = Annotated[str, StringConstraints(min_length=32, max_length=64)]
MailCode = Annotated[str, StringConstraints(pattern=r"^[0-9]{8}$")]
PaletteColor = Annotated[str, AfterValidator(_valid_palette_color)]


class LinkIn(Schema):
    """``challenge``: a random secret of the page. With it the mail also has a code, which works
    only together with the secret (``CodeIn``)."""

    email: Email
    challenge: Challenge | None = None


class TokenIn(Schema):
    token: Annotated[str, Field(min_length=1, max_length=200)]


class CodeIn(Schema):
    challenge: Challenge
    code: MailCode


class DevLinkOut(Schema):
    link: str | None


class SignupIn(Schema):
    """``captcha``: the token of Cloudflare Turnstile, needed when the server has its keys."""

    email: Email
    display_name: DisplayName
    preferred_language: Language = Language.PL
    challenge: Challenge | None = None
    captcha: Annotated[str, Field(max_length=2048)] = ""


class DemoIn(Schema):
    language: Language = Language.PL


class GoogleStartOut(Schema):
    """``url``: Google's login page, where the browser goes now."""

    url: str


class GoogleIn(Schema):
    """What Google added to our address on the way back."""

    code: Annotated[str, Field(min_length=1, max_length=2000)]
    state: Annotated[str, Field(min_length=1, max_length=200)]


class GoogleSignupIn(Schema):
    ticket: Annotated[str, Field(min_length=1, max_length=1000)]
    display_name: DisplayName
    preferred_language: Language = Language.PL


class MembershipOut(Schema):
    """``manages``: the parts the person edits (the owner all, a manager the ones given to them);
    the settings are the owner's. ``week_starts_on``: the first day of a cleaning week, 0 =
    Monday."""

    id: int
    name: str
    is_owner: bool
    manages: list[ApartmentModule]
    kind: ApartmentKind
    modules: list[ApartmentModule]
    week_starts_on: int


class MeOut(Schema):
    id: int
    email: str
    display_name: str
    last_name: str
    phone: str
    preferred_language: str
    color_hex: str
    theme_from_color: bool
    is_staff: bool
    # The administrator of the system: the usage statistics tab (H11 of stage 10)
    is_superuser: bool
    can_create_apartment: bool
    apartments: list[MembershipOut]
    unread_notifications: int
    # The public demo (stage 14): when this copy goes away; ``null`` for a real account
    demo_until: datetime | None

    @staticmethod
    def resolve_can_create_apartment(obj: User) -> bool:
        return may_create_apartment(obj)

    @staticmethod
    def resolve_apartments(obj: User) -> list[dict[str, object]]:
        managed = managed_parts(obj)
        return [
            {
                "id": a.pk,
                "name": a.name,
                "is_owner": a.owner_id == obj.pk,
                "manages": [m for m in ApartmentModule if m in managed.get(a.pk, ())],
                "kind": a.kind,
                "modules": a.modules,
                "week_starts_on": a.week_starts_on,
            }
            for a in member_apartments(obj)
        ]

    @staticmethod
    def resolve_unread_notifications(obj: User) -> int:
        return obj.notifications.filter(is_read=False).count()

    @staticmethod
    def resolve_demo_until(obj: User) -> datetime | None:
        return obj.demo.expires_at if obj.demo else None


class GoogleNewOut(Schema):
    email: str
    ticket: str


class GoogleOut(Schema):
    """``me``: logged in. ``new``: no account with this address yet; the page asks for a name and
    sends it with the ``ticket`` (``GoogleSignupIn``)."""

    me: MeOut | None = None
    new: GoogleNewOut | None = None


class MePatch(PatchSchema):
    display_name: DisplayName | None = None
    last_name: LastName | None = None
    phone: Phone | None = None
    preferred_language: Language | None = None
    color_hex: PaletteColor | None = None
    theme_from_color: bool | None = None


class UserColorOut(Schema):
    color_hex: str
    taken_by: str | None = None


class BlockerOut(Schema):
    """``account_has_tenancy`` / ``account_owns_apartments`` / ``account_has_unpaid_shares``
    (with the apartments) / ``last_superuser``."""

    code: str
    apartments: list[str]


class DeletionOut(Schema):
    blockers: list[BlockerOut]
