"""The public demo (stage 14): an own copy for every visitor, nothing in or out of it."""

import json
import re
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from django.apps import apps
from django.conf import settings as django_settings
from django.core import mail, serializers
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from pytest_django import Settings

from apps.accounts.models import LinkRequest, MagicLoginToken, User
from apps.accounts.services import network_of
from apps.apartments.models import Apartment, OwnershipTransfer, Room, Tenancy
from apps.demo import sample, services
from apps.demo.models import DemoCopy
from apps.notifications.models import Notification, NotificationDelivery
from apps.usage.models import UsageEvent

Visit = Callable[..., Client]


@pytest.fixture
def visit(db: None, settings: Settings) -> Visit:
    """``visit(language)``: the client of a new visitor, each from another address."""
    settings.ALLOW_DEMO = True
    count = 0

    def start(language: str = "pl") -> Client:
        nonlocal count
        count += 1
        client = Client(REMOTE_ADDR=f"203.0.113.{count}")
        response = post(client, "/api/auth/demo/", {"language": language})
        assert response.status_code == 200, response.content
        return client

    return start


def post(client: Client, url: str, body: object = None, method: str = "post") -> Any:
    return getattr(client, method)(url, json.dumps(body or {}), content_type="application/json")


def me(client: Client) -> dict[str, Any]:
    found: dict[str, Any] = client.get("/api/auth/me/").json()
    return found


def ids(client: Client) -> dict[str, int]:
    """The apartments of the copy by kind."""
    return {a["kind"]: a["id"] for a in me(client)["apartments"]}


def everything() -> dict[str, list[Any]]:
    """Every row of the app, but the log behind the rate limit."""
    return {
        model._meta.label: json.loads(serializers.serialize("json", model._default_manager.all()))
        for model in apps.get_models()
        if model.__module__.startswith("apps.") and model is not LinkRequest
    }


def test_only_when_switched_on(db: None, client: Client, settings: Settings) -> None:
    assert client.get("/api/config/").json()["allow_demo"] is False
    refused = post(client, "/api/auth/demo/")
    assert (refused.status_code, refused.json()["code"]) == (403, "demo_disabled")
    settings.ALLOW_DEMO = True
    assert client.get("/api/config/").json()["allow_demo"] is True
    strict = Client(enforce_csrf_checks=True)
    assert post(strict, "/api/auth/demo/").json()["code"] == "csrf_failed"
    assert not User.objects.exists() and not DemoCopy.objects.exists()


def test_every_visitor_has_an_own_copy_for_a_day(visit: Visit) -> None:
    first, second = visit(), visit("en")
    now = timezone.now()
    for client, names in (
        (first, ["Dom rodzinny", "Na wynajem", "Współlokatorzy"]),
        (second, ["Family home", "Rental flat", "Shared flat"]),
    ):
        user = me(client)
        assert [a["name"] for a in user["apartments"]] == names
        assert {a["kind"]: a["is_owner"] for a in user["apartments"]} == {
            "FAMILY": True,
            "SHARED": False,
            "RENTAL": True,
        }
        copy = DemoCopy.objects.get(people=user["id"])
        assert abs(copy.expires_at - now - timedelta(hours=24)) < timedelta(minutes=1)
        # The session ends together with the copy
        assert client.session.get_expiry_date() == copy.expires_at
        for apartment in user["apartments"]:
            board = client.get(f"/api/apartments/{apartment['id']}/dashboard/")
            assert board.status_code == 200
    # Neither sees the other's
    for pk in ids(second).values():
        assert first.get(f"/api/apartments/{pk}/").status_code == 404
        assert first.get(f"/api/apartments/{pk}/dashboard/").status_code == 404
    assert mail.outbox == []


def test_the_english_copy_is_in_english(visit: Visit) -> None:
    """``say()`` fails on a text without its English one; here: no Polish text got past it."""
    visitor = me(visit("en"))["id"]
    names = {"Paweł", "Bąk", "Staś", "Wyrównanie"}  # the last: a bilingual entry of the app
    for label, rows in everything().items():
        for row in rows:
            if row["fields"].get("recipient", visitor) != visitor:
                continue  # a notification of somebody else, in their language
            for field, value in row["fields"].items():
                words = re.findall(r"\w+", str(value))
                polish = [w for w in words if re.search("[ąćęłńóśźż]", w.lower())]
                assert set(polish) <= names, (label, field, value)


def test_whatever_happened_in_it_the_copy_goes_without_a_trace(
    visit: Visit, make_user: Callable[..., User], owner: User, apartment: Apartment
) -> None:
    real = make_user("ania@example.com", "Ania", last_name="Tajna", phone="+48600100200")
    before = everything()
    client = visit()
    home, flat, rental = (ids(client)[kind] for kind in ("FAMILY", "SHARED", "RENTAL"))
    today = timezone.localdate().isoformat()

    # A real address typed in: not looked up (no name or phone comes back) and not kept
    room = client.get(f"/api/apartments/{rental}/rooms/").json()[1]["id"]
    person = {"email": real.email, "display_name": "Ania", "start_date": today}
    contact = {"last_name": "Nowa", "phone": "+48000000009"}
    added = post(
        client, f"/api/apartments/{rental}/tenancies/", {**person, **contact, "room_id": room}
    )
    assert added.status_code == 201, added.content
    assert (added.json()["last_name"], added.json()["has_account"]) == ("Nowa", True)
    assert re.fullmatch(r"ania-[0-9a-f]{10}@demo-copy\.invalid", added.json()["email"])
    people = client.get(f"/api/apartments/{home}/tenancies/").json()
    child = next(p for p in people if not p["has_account"])
    given = post(
        client,
        f"/api/apartments/{home}/tenancies/{child['id']}/",
        {"email": real.email},
        "patch",
    )
    assert given.status_code == 200, given.content
    assert given.json()["email"].endswith("@demo-copy.invalid")
    nina = next(
        p
        for p in client.get(f"/api/apartments/{rental}/tenancies/").json()
        if p["display_name"] == "Nina"
    )
    handover = {**person, **contact, "email": owner.email, "end_date": today}
    del handover["start_date"]
    replaced = post(client, f"/api/apartments/{rental}/tenancies/{nina['id']}/replace/", handover)
    assert replaced.status_code == 201, replaced.content

    # The visitor moves in, as on a real account
    own = {**person, "email": me(client)["email"], "room_id": room}
    moved = post(client, f"/api/apartments/{rental}/tenancies/", own)
    assert (moved.status_code, moved.json().get("role")) == (201, "OWNER_RESIDENT"), moved.content

    # Work in every part of the app, and an apartment more
    new = post(client, "/api/apartments/", {"name": "Drugi dom", "kind": "FAMILY"})
    assert new.status_code == 201, new.content
    for url, body in (
        (f"/api/apartments/{flat}/expenses/", {"expense_date": today, "amount": "10.00"}),
        (f"/api/apartments/{home}/maintenance/", {"name": "Rower", "interval_days": 30}),
        (
            f"/api/apartments/{new.json()['id']}/waste/",
            {"pickups": [{"fraction": "MIXED", "date": today}]},
        ),
    ):
        done = post(client, url, body)
        assert done.status_code in (200, 201), (url, done.content)
    swap = client.get(f"/api/cleaning-swaps/?apartment_id={flat}").json()[0]
    answered = post(client, f"/api/cleaning-swaps/{swap['id']}/respond/", {"accept": True})
    assert answered.status_code == 200, answered.content
    categories = {"email_categories": ["BILLS"]}
    assert post(client, "/api/notifications/settings/", categories, "patch").status_code == 200

    assert mail.outbox == []
    assert not MagicLoginToken.objects.exists() and not NotificationDelivery.objects.exists()
    assert not Tenancy.objects.filter(user__in=[real, owner]).exists()

    assert post(client, "/api/auth/logout/").status_code == 204
    assert client.get("/api/auth/me/").status_code == 401
    assert everything() == before


def test_what_the_demo_cannot_do(visit: Visit, settings: Settings) -> None:
    settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_BOT_NAME = "1:x", "bot"
    client = visit()
    home, rental = ids(client)["FAMILY"], ids(client)["RENTAL"]
    nina = next(
        p
        for p in client.get(f"/api/apartments/{rental}/tenancies/").json()
        if p["display_name"] == "Nina"
    )
    refused = [
        post(client, "/api/auth/me/delete-request/"),
        post(client, "/api/notifications/telegram/link/"),
        post(
            client,
            "/api/notifications/whatsapp/",
            {"phone": "+48600100200", "apikey": "123456"},
            "put",
        ),
        post(client, "/api/contact/", {"message": "Hej"}),
        post(client, f"/api/apartments/{rental}/tenancies/{nina['id']}/invite/"),
        post(
            client,
            f"/api/apartments/{home}/transfer/",
            {"email": "ania@example.com", "display_name": "Ania", "code": "12345678"},
        ),
        post(client, f"/api/apartments/{home}/transfer-code/", {"email": "ania@example.com"}),
        client.post(
            f"/api/apartments/{home}/cover/",
            {"file": django_settings.FRONTEND_DIR.joinpath("public/og-image.jpg").open("rb")},
        ),
    ]
    assert [(r.status_code, r.json()["code"]) for r in refused] == [(403, "demo_unavailable")] * 8
    assert mail.outbox == []
    assert not OwnershipTransfer.objects.exists() and not MagicLoginToken.objects.exists()
    # The usage statistics are about the real people
    event = {"kind": "VIEW", "name": "home", "route": "home"}
    assert post(client, "/api/usage/events/", {"events": [event]}).status_code == 204
    assert not UsageEvent.objects.exists()


def test_a_person_of_the_demo_joins_nothing_outside(
    visit: Visit,
    api: Callable[[User], Client],
    owner: User,
    apartment: Apartment,
    rooms: list[Room],
    offer: Callable[..., Any],
    settings: Settings,
) -> None:
    email = me(visit())["email"]
    guest = Client()
    settings.ALLOW_PUBLIC_SIGNUP = True
    assert post(guest, "/api/auth/request-link/", {"email": email}).status_code == 204
    signup = {"email": email, "display_name": "X"}
    assert post(guest, "/api/auth/signup/", signup).status_code == 204
    client = api(owner)
    person = {
        "email": email,
        "display_name": "X",
        "last_name": "Y",
        "phone": "+48600100200",
        "room_id": rooms[0].pk,
        "start_date": "2026-01-01",
    }
    assert mail.outbox == [] and not MagicLoginToken.objects.exists()
    offered = offer(client, apartment.pk, signup)
    assert (offered.status_code, offered.json()["code"]) == (400, "transfer_inactive_user")
    assert [m.to for m in mail.outbox] == [[owner.email]]  # the code, nothing to the address
    mail.outbox.clear()
    # The owner may type the made-up address: it stays his note, never the person of the demo
    added = post(client, f"/api/apartments/{apartment.pk}/tenancies/", person)
    assert added.status_code == 201
    link = str(mail.outbox[0].body).split("token=")[1].split()[0]
    opened = post(guest, "/api/auth/verify-token/", {"token": link})
    assert (opened.status_code, opened.json()["code"]) == (400, "invalid_token")
    assert apartment.tenancies.get().user.demo is None


def test_the_limits(
    visit: Visit,
    api: Callable[[User], Client],
    owner: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signed_in = post(api(owner), "/api/auth/demo/")
    assert (signed_in.status_code, signed_in.json()["code"]) == (409, "already_logged_in")

    client = visit()
    monkeypatch.setattr(services, "MAX_COPIES", 1)
    full = post(Client(REMOTE_ADDR="203.0.113.99"), "/api/auth/demo/")
    assert (full.status_code, full.json()["code"]) == (503, "demo_full")
    monkeypatch.setattr(services, "MAX_COPIES", 50)
    monkeypatch.setattr(services, "MAX_PER_NETWORK", 1)
    again = post(Client(REMOTE_ADDR="203.0.113.1"), "/api/auth/demo/")
    assert (again.status_code, again.json()["code"]) == (429, "demo_full")
    assert DemoCopy.objects.count() == 1

    # Changes and PDF files count, looking does not; ending the demo works to the last
    copy = DemoCopy.objects.get()
    home = ids(client)["FAMILY"]
    assert copy.writes == 0
    monkeypatch.setattr(services, "MAX_WRITES", 2)
    assert post(client, "/api/notifications/mark-read/").status_code == 200
    pdf = f"/api/apartments/{home}/reports/pdf/"
    assert client.get(pdf).json()["code"] != "demo_limit"
    for refused in (
        client.get(pdf),
        client.get("/api/shares/1/export-pdf/"),  # refused before the share is looked up
        post(client, "/api/notifications/mark-read/"),
    ):
        assert (refused.status_code, refused.json()["code"]) == (429, "demo_limit")
    assert client.get("/api/auth/me/").status_code == 200
    assert post(client, "/api/auth/logout/").status_code == 204
    assert not DemoCopy.objects.exists()


def test_new_copies_are_rate_limited_per_network(visit: Visit) -> None:
    """An IPv6 visitor has a whole /64: it counts as one."""
    assert network_of("2001:db8:1:2:3:4:5:6") == "2001:db8:1:2::"
    assert network_of("203.0.113.7") == "203.0.113.7"
    assert network_of("::ffff:203.0.113.7") == "203.0.113.7"
    assert network_of("unknown") == "unknown"
    codes = [
        post(Client(REMOTE_ADDR=f"2001:db8:1:2::{i}"), "/api/auth/demo/").status_code
        for i in range(1, 5)
    ]
    assert codes == [200, 200, 200, 429]


def test_a_copy_that_failed_to_fill_leaves_nothing(
    visit: Visit, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object) -> None:
        raise RuntimeError("no")

    monkeypatch.setattr(sample.Sample, "_rental", broken)
    client = Client(raise_request_exception=False)
    assert post(client, "/api/auth/demo/").status_code == 500
    assert not User.objects.exists() and not Apartment.objects.exists()
    assert not DemoCopy.objects.exists()


def test_the_expired_copies_go_each_on_its_own(
    visit: Visit, monkeypatch: pytest.MonkeyPatch
) -> None:
    clients = [visit(), visit(), visit()]
    broken, gone, running = (me(c)["id"] for c in clients)
    past = timezone.now() - timedelta(minutes=1)
    expired = DemoCopy.objects.filter(people__in=[broken, gone])
    DemoCopy.objects.filter(pk__in=list(expired.values_list("pk", flat=True))).update(
        expires_at=past
    )
    wipe = sample.wipe
    monkeypatch.setattr(
        services, "wipe", lambda found: 1 / 0 if found.filter(owner=broken) else wipe(found)
    )
    call_command("prune_demo", verbosity=0)
    visitors = User.objects.filter(display_name="Mieszko").values_list("pk", flat=True)
    assert set(visitors) == {broken, running}
    monkeypatch.undo()
    call_command("prune_demo", verbosity=0)
    assert list(visitors.all()) == [running]
    assert Apartment.objects.count() == 3
    assert clients[1].get("/api/auth/me/").status_code == 401


def test_no_reminders_in_the_demo(visit: Visit) -> None:
    client = visit()
    before = Notification.objects.count()
    tomorrow = timezone.localdate() + timedelta(days=1)
    for hour in ("08:05", "18:05"):
        call_command("send_reminders", now=f"{tomorrow}T{hour}", verbosity=0)
        call_command("send_reminders", now=f"{timezone.localdate()}T{hour}", verbosity=0)
    assert Notification.objects.count() == before
    assert mail.outbox == []
    assert me(client)["unread_notifications"] > 0  # what the others did, from the start
