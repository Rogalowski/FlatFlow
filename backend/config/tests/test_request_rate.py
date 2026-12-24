"""One address may ask only so often in a minute (S21 of docs/SECURITY_AUDIT.md)."""

import time
from collections.abc import Callable
from itertools import count
from typing import Any

import pytest
from django.test import Client
from pytest_django import Settings

from config import middleware
from config.management.commands import watch_log

Get = Callable[..., Any]


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Callable[[float], None]:
    def set_to(seconds: float) -> None:
        monkeypatch.setattr(time, "time", lambda: seconds)

    set_to(1_798_111_215.4)  # 15 seconds into a minute
    return set_to


@pytest.fixture
def get(settings: Settings, clock: Callable[[float], None], monkeypatch: pytest.MonkeyPatch) -> Get:
    """``get(path, address)`` with a limit of 30 and nothing counted yet."""
    settings.REQUESTS_PER_MINUTE = 30
    monkeypatch.setattr(time, "process_time", lambda: 0.0)
    middleware.POINTS[:] = bytes(len(middleware.POINTS))

    def send(path: str = "/robots.txt", address: str = "203.0.113.7") -> Any:
        return Client(REMOTE_ADDR=address).get(path)

    return send


def test_an_address_over_the_limit_waits_for_the_next_minute(
    get: Get, clock: Callable[[float], None], caplog: pytest.LogCaptureFixture
) -> None:
    assert [get().status_code for _ in range(30)] == [200] * 30
    refused = get()
    assert (refused.status_code, refused["Retry-After"]) == (429, "45")
    assert "Spróbuj za minutę." in refused.content.decode()
    assert get("/api/config/").json()["code"] == "rate_limited"
    for header in ("Content-Security-Policy", "Permissions-Policy", "X-Content-Type-Options"):
        assert header in refused, header
    assert get(address="203.0.113.8").status_code == 200  # nobody else waits
    for _ in range(60):
        get()
    # A line for each whole limit: a flood in the log would hide the rest
    lines = [record.getMessage() for record in caplog.records]
    assert lines == ["Security: request limit hit from 203.0.113.7"] * 3
    assert watch_log.count(lines) == {"floods": 3}
    clock(1_798_111_260)
    assert get().status_code == 200


def test_guessing_ends_ten_times_sooner(get: Get) -> None:
    assert [get("/.env").status_code for _ in range(4)] == [404, 404, 404, 429]
    assert get().status_code == 429
    # A guest's page asks who is logged in: no guessing
    asked = [get("/api/auth/me/", "203.0.113.8").status_code for _ in range(30)]
    assert asked == [401] * 30


def test_the_time_of_the_processor_counts_too(get: Get, monkeypatch: pytest.MonkeyPatch) -> None:
    """A small file may be a huge photo: a second of work for one request."""
    now = count(0.0, 0.55)  # each request takes 0.55 s
    monkeypatch.setattr(time, "process_time", lambda: next(now))
    assert [get().status_code for _ in range(3)] == [200, 200, 429]  # 1 + 5 x 3 points each


def test_an_ipv6_visitor_has_one_limit_for_the_whole_network(get: Get) -> None:
    for i in range(3):
        assert get("/.env", f"2001:db8:1:2::{i}").status_code == 404
    assert get(address="2001:db8:1:2:ffff::1").status_code == 429
    assert get(address="2001:db8:1:3::1").status_code == 200
