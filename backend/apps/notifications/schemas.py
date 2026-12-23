from datetime import datetime
from typing import Annotated

from ninja import Schema
from pydantic import Field, StringConstraints

from apps.accounts.schemas import Phone
from apps.core import crypto
from apps.core.schemas import PatchSchema
from apps.notifications import telegram
from apps.notifications.models import Category, NotificationSettings


class NotificationOut(Schema):
    id: int
    apartment_id: int | None
    event_type: str
    title: str
    body: str
    action_url: str
    related_object_type: str
    related_object_id: int | None
    is_read: bool
    read_at: datetime | None
    email_sent: bool
    created_at: datetime


class MarkReadIn(Schema):
    """``ids`` omitted: every notification of the user."""

    ids: list[int] | None = None


class MarkReadOut(Schema):
    updated: int


class ChannelsOut(Schema):
    """Categories each channel carries (only important events leave the app); whether
    Telegram is set up on this server and connected for the user."""

    email_categories: list[Category]
    telegram_categories: list[Category]
    whatsapp_categories: list[Category]
    telegram_available: bool
    telegram_connected: bool
    whatsapp_available: bool
    whatsapp_connected: bool
    whatsapp_hint: str

    @staticmethod
    def resolve_telegram_available(obj: NotificationSettings) -> bool:
        return telegram.enabled()

    @staticmethod
    def resolve_telegram_connected(obj: NotificationSettings) -> bool:
        return bool(obj.telegram_chat_id)

    @staticmethod
    def resolve_whatsapp_available(obj: NotificationSettings) -> bool:
        return crypto.available()

    @staticmethod
    def resolve_whatsapp_connected(obj: NotificationSettings) -> bool:
        return bool(obj.whatsapp_secret)


class WhatsAppIn(Schema):
    """The number (international format) and the user's own CallMeBot key."""

    phone: Phone
    apikey: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=64)]


class LinkOut(Schema):
    url: str


Chosen = Annotated[list[Category], Field(max_length=len(Category))]


class ChannelsPatch(PatchSchema):
    email_categories: Chosen | None = None
    telegram_categories: Chosen | None = None
    whatsapp_categories: Chosen | None = None
