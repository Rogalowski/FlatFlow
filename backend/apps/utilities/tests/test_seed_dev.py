"""``seed_dev``: three fictional apartments for the developer, next to the real data."""

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest
from django.apps import apps
from django.core import mail, serializers
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from django.utils import timezone
from pytest_django import DjangoCaptureOnCommitCallbacks, Settings

from apps.accounts.models import User
from apps.apartments.models import Apartment
from apps.notifications.models import NotificationDelivery
from apps.utilities.management.commands.seed_dev import ADDRESS, FAMILY, FLAT, RENTAL
from apps.utilities.models import BillingPeriod

ACCOUNTS = "@dev.invalid"


@pytest.fixture
def jacek(db: None, settings: Settings) -> User:
    settings.DEBUG = True
    return User.objects.create_superuser(email="owner@example.com", display_name="Jacek")


def everything() -> dict[tuple[str, Any], str]:
    """Every row of the app but the accounts of the test people."""
    rows: dict[tuple[str, Any], str] = {}
    for model in apps.get_models():
        if model.__module__.startswith("apps."):
            for row in json.loads(serializers.serialize("json", model._default_manager.all())):
                if not str(row["fields"].get("email", "")).endswith(ACCOUNTS):
                    rows[row["model"], row["pk"]] = json.dumps(row["fields"], sort_keys=True)
    return rows


def test_it_changes_nothing_in_the_real_data_and_goes_away_whole(
    jacek: User, django_capture_on_commit_callbacks: DjangoCaptureOnCommitCallbacks
) -> None:
    call_command("seed_2026", owner_email=jacek.email, verbosity=0)
    call_command("seed_history", verbosity=0)
    real = everything()
    with django_capture_on_commit_callbacks(execute=True):
        call_command("seed_dev", verbosity=0)
    seeded = everything()
    assert {key: seeded.get(key) for key in real} == real
    assert Apartment.objects.filter(address=ADDRESS).count() == 3
    assert mail.outbox == []
    assert not NotificationDelivery.objects.exists()

    call_command("seed_dev", verbosity=0)  # already there
    assert everything() == seeded
    people = User.objects.count()
    call_command("seed_dev", reset=True, verbosity=0)
    assert (Apartment.objects.count(), User.objects.count()) == (4, people)
    call_command("seed_dev", remove=True, verbosity=0)
    assert everything() == real


def test_every_kind_with_another_role_of_the_owner(
    jacek: User, api: Callable[[User], Client]
) -> None:
    call_command("seed_dev", owner_email=jacek.email, verbosity=0)
    client = api(jacek)
    mine = {m["name"]: m for m in client.get("/api/auth/me/").json()["apartments"]}
    boards = {
        name: client.get(f"/api/apartments/{m['id']}/dashboard/").json() for name, m in mine.items()
    }
    assert {name: (m["kind"], m["is_owner"]) for name, m in mine.items()} == {
        FAMILY: ("FAMILY", True),
        FLAT: ("SHARED", False),
        RENTAL: ("RENTAL", True),
    }
    assert mine[FLAT]["manages"] == ["BILLING", "WASTE"]
    assert mine[RENTAL]["modules"] == ["BILLING", "MAINTENANCE"]

    family, flat, rental = boards[FAMILY], boards[FLAT], boards[RENTAL]
    assert family["payments"]["to_collect"] is None
    assert family["utilities"]["draft"] and family["utilities"]["change_percent"]
    assert family["cleaning"]["my_next"] and family["waste"]["ends_soon"] is False
    names = [p.user.display_name for p in Apartment.objects.get(name=FAMILY).tenancies.all()]
    assert names == ["Jacek", "Marta", "Staś"]
    # He manages the bills of the flat and is late with his own; Liam owes the rest of one
    assert (flat["payments"]["own_overdue_count"], flat["payments"]["open_count"]) == (1, 2)
    assert flat["waste"]["ends_soon"] is True
    swaps = client.get(f"/api/cleaning-swaps/?apartment_id={mine[FLAT]['id']}").json()
    assert [(s["status"], s["requester"]["display_name"]) for s in swaps] == [("PENDING", "Liam")]
    assert (rental["payments"]["own_due"], rental["payments"]["open_count"]) == (None, 1)
    pawel = User.objects.get(email=f"pawel{ACCOUNTS}")
    assert api(pawel).get(f"/api/apartments/{mine[RENTAL]['id']}/").status_code == 403


@pytest.mark.parametrize("day", ["2027-01-01", "2027-03-31", "2028-02-29", "2026-12-31"])
def test_it_works_on_any_day(jacek: User, monkeypatch: pytest.MonkeyPatch, day: str) -> None:
    now = timezone.make_aware(datetime.fromisoformat(f"{day}T08:00"))
    monkeypatch.setattr(timezone, "now", lambda: now)
    call_command("seed_dev", owner_email=jacek.email, verbosity=0)
    periods = BillingPeriod.objects.filter(apartment__name=FLAT).order_by("date_from")
    assert [p.status for p in periods] == ["PUBLISHED"] * 5
    assert (periods[3].due_date or now.date()) < now.date() < (periods[4].due_date or now.date())


def test_only_with_debug_and_the_full_reset_still_works(jacek: User, settings: Settings) -> None:
    settings.DEBUG = False
    for options in ({}, {"reset": True}, {"remove": True}):
        with pytest.raises(CommandError, match="DEBUG=True"):
            call_command("seed_dev", owner_email=jacek.email, **options)
    assert not Apartment.objects.exists()
    settings.DEBUG = True
    call_command("seed_dev", owner_email=jacek.email, verbosity=0)
    call_command("reset_seed", owner_email=jacek.email, only_2026=True)
    assert [a.name for a in Apartment.objects.all()] == ["Na Krzywka"]
    assert not User.objects.filter(email__endswith=".invalid", has_account=False).exists()
