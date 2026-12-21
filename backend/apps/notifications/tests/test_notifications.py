from collections.abc import Callable
from datetime import date
from decimal import Decimal as D

import pytest
from django.core import mail
from django.test import Client

from apps.accounts.models import User
from apps.notifications.models import Notification
from apps.notifications.services import notify

JSON = "application/json"
BILL = {
    "label": "01/2026",
    "apartment_name": "Na Krzywka",
    "amount": D("459.89"),
    "remaining": D("259.89"),
    "due_date": date(2026, 2, 9),
    "transfer_title": "Media 01/2026 - Ola",
}


def test_rendered_in_the_recipients_language_with_local_numbers(
    make_user: Callable[..., User],
) -> None:
    pl, en = make_user("jan@example.com", "Jan"), make_user("ann@example.com", "Ann", language="en")
    polish = notify(pl, "BILL_PUBLISHED", BILL)
    english = notify(en, "BILL_PUBLISHED", BILL, action_url="/apartments/1/billing/2", email=True)

    assert polish.title == "Rozliczenie 01/2026: 459,89 zł do zapłaty"
    assert "termin 09.02.2026" in polish.body
    assert polish.email_sent is False
    assert english.title == "Bill 01/2026: 459.89 PLN to pay"
    assert english.email_sent and english.email_sent_at is not None
    assert mail.outbox[0].subject == "FlatFlow: Bill 01/2026: 459.89 PLN to pay"
    assert "http://testserver/apartments/1/billing/2" in str(mail.outbox[0].body)


def test_a_failed_mail_keeps_the_notification(
    make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    def smtp_down(*args: object, **kwargs: object) -> None:
        raise ConnectionRefusedError

    monkeypatch.setattr("apps.notifications.services.send_mail", smtp_down)
    notice = notify(make_user("jan@example.com"), "BILL_PUBLISHED", BILL, email=True)
    assert Notification.objects.filter(pk=notice.pk, email_sent=False).exists()


def test_bell_lists_own_notifications_and_marks_them_read(
    make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    jan, ann = make_user("jan@example.com", "Jan"), make_user("ann@example.com", "Ann")
    first = notify(jan, "BILL_PUBLISHED", BILL)
    notify(jan, "PAYMENT_OVERDUE", BILL)
    notify(ann, "BILL_PUBLISHED", BILL)
    client = api(jan)

    assert client.get("/api/auth/me/").json()["unread_notifications"] == 2
    listed = client.get("/api/notifications/").json()
    assert [n["event_type"] for n in listed] == ["PAYMENT_OVERDUE", "BILL_PUBLISHED"]
    assert client.post(
        "/api/notifications/mark-read/", {"ids": [first.pk]}, content_type=JSON
    ).json() == {"updated": 1}
    assert [n["id"] for n in client.get("/api/notifications/?unread_only=true").json()] == [
        listed[0]["id"]
    ]
    # Someone else's id is not touched
    other = Notification.objects.get(recipient=ann)
    assert client.post(
        "/api/notifications/mark-read/", {"ids": [other.pk]}, content_type=JSON
    ).json() == {"updated": 0}
    assert client.post("/api/notifications/mark-read/", {}, content_type=JSON).json() == {
        "updated": 1
    }
    assert client.get("/api/auth/me/").json()["unread_notifications"] == 0
