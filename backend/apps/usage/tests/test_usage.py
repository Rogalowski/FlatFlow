"""Usage statistics (H9 of stage 10): the browser records names only, the superuser reads."""

import io
from collections.abc import Callable
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from apps.accounts.deletion import delete_account
from apps.accounts.models import User
from apps.usage import services
from apps.usage.models import UsageEvent

JSON = "application/json"
EVENTS = "/api/usage/events/"
STATS = "/api/usage/stats/"


def test_events_are_recorded_and_only_the_superuser_sees_the_summary(
    make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    ola, kamil = make_user("ola@example.com", "Ola"), make_user("kamil@example.com", "Kamil")
    admin = make_user("admin@example.com", "Admin", is_staff=True, is_superuser=True)
    batch = {
        "events": [
            {"kind": "VIEW", "name": "billing"},
            {"kind": "CLICK", "name": "billing.publish", "route": "period"},
            {"kind": "CLICK", "name": "link:expenses", "route": "billing"},
        ]
    }
    assert api(ola).post(EVENTS, batch, JSON).status_code == 204
    single = {"events": [{"kind": "VIEW", "name": "billing"}]}
    assert api(kamil).post(EVENTS, single, JSON).status_code == 204
    # Free text or ids never go in: only the app's own names
    for bad in ("Ola Lis", "/apartments/1", "x" * 121):
        refused = api(ola).post(EVENTS, {"events": [{"kind": "CLICK", "name": bad}]}, JSON)
        assert refused.status_code == 422, bad
    too_many = {"events": [{"kind": "VIEW", "name": "billing"}] * 51}
    assert api(ola).post(EVENTS, too_many, JSON).status_code == 422
    assert Client().post(EVENTS, batch, JSON).status_code == 401

    denied = api(ola).get(STATS)
    assert (denied.status_code, denied.json()["code"]) == (403, "superuser_only")
    summary = api(admin).get(STATS + "?days=7").json()
    assert (summary["days"], summary["views"], summary["clicks"]) == (7, 2, 2)
    assert (summary["active_1"], summary["active_30"], summary["users_total"]) == (2, 2, 3)
    assert summary["pages"] == [{"name": "billing", "count": 2}]
    assert {a["name"] for a in summary["actions"]} == {"billing.publish", "link:expenses"}
    assert [d["events"] for d in summary["per_day"]] == [4]
    people = {p["display_name"]: p for p in summary["people"]}
    assert (people["Ola"]["events"], people["Ola"]["clicks"], people["Ola"]["top_page"]) == (
        3,
        2,
        "billing",
    )
    assert people["Ola"]["email"] == "ola@example.com"
    assert api(admin).get(STATS + "?days=0").status_code == 422


def test_a_script_does_not_fill_the_database(
    make_user: Callable[..., User],
    api: Callable[[User], Client],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(services, "EVENTS_PER_DAY", 5)
    ola, kamil = make_user("ola@example.com"), make_user("kamil@example.com")

    def kept(user: User, count: int = 3) -> int:
        batch = {"events": [{"kind": "VIEW", "name": "billing"}] * count}
        assert api(user).post(EVENTS, batch, JSON).status_code == 204
        return UsageEvent.objects.filter(user=user).count()

    assert [kept(ola), kept(ola), kept(ola), kept(kamil)] == [3, 5, 5, 3]
    UsageEvent.objects.update(created_at=timezone.now() - timedelta(days=1, minutes=1))
    assert kept(ola) == 8  # a new day


def test_old_events_go_and_a_deleted_account_leaves_only_the_counts(
    make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    ola = make_user("ola@example.com", "Ola")
    api(ola).post(EVENTS, {"events": [{"kind": "VIEW", "name": "cleaning"}] * 2}, JSON)
    UsageEvent.objects.filter(pk=UsageEvent.objects.earliest("pk").pk).update(
        created_at=timezone.now() - timedelta(days=181)
    )
    call_command("prune_usage", stdout=io.StringIO())
    assert UsageEvent.objects.count() == 1
    delete_account(ola, timezone.localdate())
    left = UsageEvent.objects.get()
    assert (left.user_id, left.name) == (None, "cleaning")
