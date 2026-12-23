from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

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
    assert mail.outbox[0].subject == "Mieszkownik: Bill 01/2026: 459.89 PLN to pay"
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
    listed = client.get("/api/notifications/").json()["results"]
    assert [n["event_type"] for n in listed] == ["PAYMENT_OVERDUE", "BILL_PUBLISHED"]
    assert client.post(
        "/api/notifications/mark-read/", {"ids": [first.pk]}, content_type=JSON
    ).json() == {"updated": 1}
    unread = client.get("/api/notifications/?unread_only=true").json()["results"]
    assert [n["id"] for n in unread] == [listed[0]["id"]]
    # Someone else's id is not touched
    other = Notification.objects.get(recipient=ann)
    assert client.post(
        "/api/notifications/mark-read/", {"ids": [other.pk]}, content_type=JSON
    ).json() == {"updated": 0}
    assert client.post("/api/notifications/mark-read/", {}, content_type=JSON).json() == {
        "updated": 1
    }
    assert client.get("/api/auth/me/").json()["unread_notifications"] == 0


def _pages(client: Client, url: str) -> list[list[int]]:
    """Follow ``next`` to the end: the ids of every page."""
    pages: list[list[int]] = []
    while url:
        body = client.get(url).json()
        pages.append([n["id"] for n in body["results"]])
        url = body["next"]
    return pages


def test_the_list_comes_in_pages_newest_first_without_gaps_or_repeats(
    make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    """G3 of stage 6: cursor pages; equal times (a reminder run) do not lose or repeat rows."""
    jan, ann = make_user("jan@example.com", "Jan"), make_user("ann@example.com", "Ann")
    same = timezone.now() - timedelta(hours=1)
    made = [notify(jan, "BILL_PUBLISHED", BILL, now=same) for _ in range(4)]
    made += [
        notify(jan, "PAYMENT_OVERDUE", BILL, now=same + timedelta(minutes=i)) for i in range(3)
    ]
    notify(ann, "BILL_PUBLISHED", BILL)
    client = api(jan)

    pages = _pages(client, "/api/notifications/?page_size=3")
    assert [len(p) for p in pages] == [3, 3, 1]
    newest_first = [n.pk for n in sorted(made, key=lambda n: (n.created_at, n.pk), reverse=True)]
    assert [i for p in pages for i in p] == newest_first

    # A newer notification does not shift the pages already being read
    first = client.get("/api/notifications/?page_size=3").json()
    notify(jan, "BILL_PUBLISHED", BILL)
    second = client.get(first["next"]).json()["results"]
    assert [n["id"] for n in second] == newest_first[3:6]

    assert len(client.get("/api/notifications/").json()["results"]) == 8  # default page: 20
    Notification.objects.bulk_create(
        Notification(recipient=jan, event_type="BILL_PUBLISHED", title="x", body="x")
        for _ in range(50)
    )
    assert len(client.get("/api/notifications/?page_size=500").json()["results"]) == 50  # cap
    assert client.get("/api/notifications/?cursor=nonsense").status_code == 422


def test_pages_of_unread_only(
    make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    jan = make_user("jan@example.com", "Jan")
    notices = [notify(jan, "BILL_PUBLISHED", BILL) for _ in range(5)]
    Notification.objects.filter(pk__in=[notices[0].pk, notices[3].pk]).update(is_read=True)
    pages = _pages(api(jan), "/api/notifications/?unread_only=true&page_size=2")
    assert [i for p in pages for i in p] == [notices[4].pk, notices[2].pk, notices[1].pk]


def test_each_user_chooses_the_categories_of_e_mail(
    make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    """K1 of stage 7: by default as before; a category off = no mail, the bell still has it."""
    jan, ann = make_user("jan@example.com", "Jan"), make_user("ann@example.com", "Ann")
    client = api(jan)
    every = ["BILLS", "EXPENSES", "CLEANING", "MAINTENANCE", "WASTE", "ACCOUNT"]
    defaults = client.get("/api/notifications/settings/").json()
    assert [defaults[f"{c}_categories"] for c in ("email", "telegram", "whatsapp")] == [every] * 3
    changed = client.patch(
        "/api/notifications/settings/", {"email_categories": ["BILLS", "BILLS"]}, JSON
    ).json()
    assert changed["email_categories"] == ["BILLS"]
    assert (
        client.patch(
            "/api/notifications/settings/", {"email_categories": ["NOPE"]}, JSON
        ).status_code
        == 422
    )

    swap = {"requester": "Ola", "duty": "Kuchnia", "when": "08.06", "offer": "", "message": ""}
    asked = notify(jan, "SWAP_REQUESTED", swap, email=True)
    billed = notify(jan, "BILL_PUBLISHED", BILL, email=True)
    other = notify(ann, "SWAP_REQUESTED", swap, email=True)
    assert (asked.email_sent, billed.email_sent, other.email_sent) == (False, True, True)
    assert Notification.objects.filter(recipient=jan).count() == 2  # In-App always
    # Unimportant events never leave the app, whatever the caller asks
    assert (
        notify(
            ann,
            "PAYMENT_RECORDED",
            {"payment": D(1), "label": "x", "remaining": D(0), "paid": True},
            email=True,
        ).email_sent
        is False
    )
