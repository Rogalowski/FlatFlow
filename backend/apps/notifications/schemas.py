from datetime import datetime

from ninja import Schema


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
