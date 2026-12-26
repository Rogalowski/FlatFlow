"""The waste calendar over HTTP: who may change it, duplicates and limits, the reminder on the
evening before, the tile of the dashboard."""

from collections.abc import Callable
from datetime import date, timedelta
from importlib import import_module
from io import StringIO
from typing import Any

import pytest
from django.apps import apps
from django.core import mail
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import create_person, give_account
from apps.apartments.models import Apartment, Room, Tenancy
from apps.notifications.models import Notification, NotificationSettings
from apps.waste import services
from apps.waste.models import WastePickup

JSON = "application/json"
Api = Callable[[User], Client]


@pytest.fixture
def url(apartment: Apartment) -> str:
    return f"/api/apartments/{apartment.pk}/waste/"


def day(ahead: int) -> str:
    return (timezone.localdate() + timedelta(days=ahead)).isoformat()


def pickup(fraction: str, ahead: int, label: str = "") -> dict[str, str]:
    return {"fraction": fraction, "date": day(ahead), "label": label}


def add(client: Client, url: str, *pickups: dict[str, str]) -> Any:
    return client.post(url, {"pickups": list(pickups)}, content_type=JSON)


def run(at: str) -> str:
    out = StringIO()
    call_command("send_reminders", now=at, stdout=out)
    return out.getvalue().strip().rpartition("waste ")[2].split(",")[0]


def test_the_manager_adds_moves_and_removes(
    apartment: Apartment, owner: User, api: Api, url: str
) -> None:
    jacek = api(owner)
    first = add(jacek, url, pickup("PAPER", 3), pickup("PLASTIC", 3), pickup("PAPER", 3))
    assert (first.status_code, first.json()) == (201, {"added": 2, "skipped": 1})
    # The same timetable again plus one new day: only the new one
    again = add(jacek, url, pickup("PAPER", 3), pickup("PAPER", 17)).json()
    assert again == {"added": 1, "skipped": 1}
    add(jacek, url, pickup("OTHER", 3, "Choinki"), pickup("OTHER", 3, "Tekstylia"))

    rows = jacek.get(url).json()
    assert [(r["fraction"], r["label"], r["date"]) for r in rows] == [
        ("OTHER", "Choinki", day(3)),
        ("OTHER", "Tekstylia", day(3)),
        ("PAPER", "", day(3)),
        ("PLASTIC", "", day(3)),
        ("PAPER", "", day(17)),
    ]
    assert len(jacek.get(url, {"date_from": day(4), "date_to": day(16)}).json()) == 0
    assert len(jacek.get(url, {"date_from": day(4), "date_to": day(17)}).json()) == 1

    paper = rows[2]["id"]
    taken = jacek.patch(f"{url}{paper}/", {"date": day(17)}, content_type=JSON)
    assert (taken.status_code, taken.json()["code"]) == (409, "pickup_exists")
    WastePickup.objects.update(last_notified_at=timezone.now())
    moved = jacek.patch(f"{url}{paper}/", {"date": day(4)}, content_type=JSON)
    assert moved.json()["date"] == day(4)
    # The reminder goes out again, for the new day
    assert WastePickup.objects.get(pk=paper).last_notified_at is None

    assert jacek.delete(f"{url}{rows[3]['id']}/").status_code == 204
    # Clearing one kind leaves the others and the past
    WastePickup.objects.create(
        apartment=apartment, fraction="PAPER", date=timezone.localdate() - timedelta(days=1)
    )
    assert jacek.delete(f"{url}?fraction=PAPER").json() == {"removed": 2}
    assert jacek.delete(f"{url}?fraction=OTHER&label=Choinki").json() == {"removed": 1}
    left = WastePickup.objects.values_list("fraction", "label")
    assert list(left) == [("PAPER", ""), ("OTHER", "Tekstylia")]


def test_wrong_values_and_the_limits(
    owner: User, api: Api, url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    jacek = api(owner)
    for bad in (
        [],
        [pickup("OTHER", 1)],
        [pickup("OTHER", 1, "   ")],
        [pickup("PAPER", 1, "Makulatura")],
        [pickup("OTHER", 1, "x" * 81)],
        [pickup("CARDBOARD", 1)],
        [pickup("PAPER", i) for i in range(1, 202)],
    ):
        assert add(jacek, url, *bad).status_code == 422, bad[:1]
    for ahead in (-1, 733):
        refused = add(jacek, url, pickup("GLASS", 1), pickup("PAPER", ahead))
        assert (refused.status_code, refused.json()["code"]) == (400, "invalid_dates")
    monkeypatch.setattr(services, "MAX_UPCOMING", 2)
    assert WastePickup.objects.count() == 0  # all or nothing
    assert add(jacek, url, pickup("PAPER", 1), pickup("PAPER", 2)).status_code == 201
    over = add(jacek, url, pickup("PAPER", 2), pickup("PAPER", 3))
    assert (over.status_code, over.json()["code"]) == (409, "too_many_pickups")
    assert add(jacek, url, pickup("PAPER", 2)).json() == {"added": 0, "skipped": 1}


def test_who_may_change_the_calendar(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Api,
    url: str,
) -> None:
    ola, kamil = make_user("ola@example.com"), make_user("kamil@example.com")
    make_tenancy(kamil, rooms[1])
    stay = make_tenancy(ola, rooms[2])
    Tenancy.objects.filter(pk=stay.pk).update(manages=["WASTE"])
    row = WastePickup.objects.create(apartment=apartment, fraction="BIO", date=timezone.localdate())

    def answers(user: User) -> list[int]:
        client = api(user)
        return [
            client.get(url).status_code,
            add(client, url, pickup("GLASS", 5)).status_code,
            client.patch(f"{url}{row.pk}/", {"date": day(2)}, content_type=JSON).status_code,
            client.delete(f"{url}?fraction=GLASS").status_code,
            client.delete(f"{url}{row.pk + 1000}/").status_code,
        ]

    assert answers(kamil) == [200, 403, 403, 403, 403]
    assert answers(make_user("obcy@example.com")) == [404] * 5
    assert answers(ola) == [200, 403, 403, 403, 403]  # a rental: only the owner edits
    Apartment.objects.update(kind="FAMILY")
    assert answers(ola) == [200, 201, 200, 200, 404]
    assert answers(owner) == [200, 201, 200, 200, 404]
    Tenancy.objects.filter(pk=stay.pk).update(manages=["CLEANING", "MAINTENANCE"])
    assert answers(ola) == [200, 403, 403, 403, 403]  # a manager, but not of the waste
    assert Client().get(url).status_code == 401
    # A row of another apartment is not found through one's own (no IDOR)
    other = Apartment.objects.create(owner=ola, name="Inne", kind="FAMILY")
    foreign = f"/api/apartments/{other.pk}/waste/{row.pk}/"
    assert api(ola).delete(foreign).status_code == 404
    assert api(ola).patch(foreign, {"date": day(3)}, content_type=JSON).status_code == 404


def test_the_reminder_goes_out_once_on_the_evening_before(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> None:
    kamil = make_user("kamil@example.com", "Kamil")
    ola = make_user("ola@example.com", "Ola", language="en")
    child = create_person("Zosia", "pl")
    make_tenancy(kamil, rooms[0])
    make_tenancy(ola, rooms[1])
    make_tenancy(child, rooms[2])
    gone = make_tenancy(make_user("byly@example.com"), rooms[2], end=date(2026, 6, 9))
    Tenancy.objects.filter(pk=gone.pk).update(status="ARCHIVED")
    make = WastePickup.objects.create
    for fraction, label in (("PLASTIC", ""), ("PAPER", ""), ("OTHER", "Choinki")):
        make(apartment=apartment, fraction=fraction, label=label, date=date(2026, 6, 10))
    make(apartment=apartment, fraction="BIO", date=date(2026, 6, 11))

    assert run("2026-06-09T17:59") == "0"
    # The residents with an account: not the owner living elsewhere, not the child
    assert run("2026-06-09T18:00") == "2"
    assert run("2026-06-09T18:30") == "0"
    told = Notification.objects.filter(event_type="WASTE_PICKUP").order_by("recipient")
    assert [(n.recipient, n.title) for n in told] == [
        (kamil, "Jutro odbiór śmieci: Choinki, papier, plastik i metal"),
        (ola, "Waste collection tomorrow: Choinki, paper, plastic and metal"),
    ]
    assert "10.06.2026" in told[0].body
    assert told[0].action_url == f"/apartments/{apartment.pk}/waste"
    assert [m.to for m in mail.outbox] == [["kamil@example.com"], ["ola@example.com"]]

    # Added late in the evening: only this one, the rest was told already
    make(apartment=apartment, fraction="GLASS", date=date(2026, 6, 10))
    assert run("2026-06-09T21:00") == "2"
    newest = Notification.objects.filter(recipient=kamil).order_by("-pk")[0]
    assert newest.title == "Jutro odbiór śmieci: szkło"

    Apartment.objects.update(modules=["BILLING"])
    assert run("2026-06-10T18:00") == "0"
    Apartment.objects.update(modules=["WASTE"])
    assert run("2026-06-10T18:30") == "2"


def test_the_bell_of_a_person_without_an_account_starts_empty(
    apartment: Apartment, rooms: list[Room], make_tenancy: Callable[..., Tenancy]
) -> None:
    child = create_person("Zosia", "pl")
    Notification.objects.create(recipient=child, event_type="CLEANING_DAY", title="x", body="y")
    give_account(child, "zosia@example.com")
    assert not child.notifications.exists()


def test_the_tile_groups_the_days_and_tells_when_the_calendar_runs_out(
    apartment: Apartment, owner: User, api: Api
) -> None:
    board = f"/api/apartments/{apartment.pk}/dashboard/"
    jacek = api(owner)
    assert jacek.get(board).json()["waste"] == {"days": [], "last_date": None, "ends_soon": True}
    today = timezone.localdate()
    make = WastePickup.objects.create
    make(apartment=apartment, fraction="ASH", date=today - timedelta(days=1))
    for ahead, fraction in ((0, "PAPER"), (0, "GLASS"), (2, "BIO"), (9, "MIXED"), (21, "BIO")):
        make(apartment=apartment, fraction=fraction, date=today + timedelta(days=ahead))
    tile = jacek.get(board).json()["waste"]
    assert [(d["date"], [p["fraction"] for p in d["pickups"]]) for d in tile["days"]] == [
        (day(0), ["GLASS", "PAPER"]),
        (day(2), ["BIO"]),
        (day(9), ["MIXED"]),
    ]
    assert (tile["last_date"], tile["ends_soon"]) == (day(21), True)
    make(apartment=apartment, fraction="BIO", date=today + timedelta(days=22))
    assert jacek.get(board).json()["waste"]["ends_soon"] is False


def test_the_migration_adds_the_category_to_saved_channels(make_user: Callable[..., User]) -> None:
    migration = import_module("apps.notifications.migrations.0008_waste")
    channels = NotificationSettings.objects.create(
        user=make_user("jan@example.com"),
        email_categories=["BILLS"],
        telegram_categories=[],
        whatsapp_categories=["BILLS", "WASTE"],
    )
    migration.add_waste(apps, None)
    channels.refresh_from_db()
    assert channels.email_categories == ["BILLS", "WASTE"]
    assert channels.telegram_categories == []  # switched off stays switched off
    assert channels.whatsapp_categories == ["BILLS", "WASTE"]
    migration.remove_waste(apps, None)
    channels.refresh_from_db()
    assert (channels.email_categories, channels.whatsapp_categories) == (["BILLS"], ["BILLS"])
