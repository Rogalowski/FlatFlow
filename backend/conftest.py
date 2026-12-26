"""Shared fixtures: users, the "Na Krzywka" apartment with its three rooms, stays, API clients."""

import re
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.core import mail
from django.test import Client
from pytest_django import Settings

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy


@pytest.fixture(autouse=True)
def _all_tests_from_one_address(settings: Settings) -> None:
    settings.REQUESTS_PER_MINUTE = 10**6


@pytest.fixture
def make_user(db: None) -> Callable[..., User]:
    def make(email: str, name: str = "", language: str = "pl", **fields: object) -> User:
        return User.objects.create_user(
            email, display_name=name or email.split("@")[0], preferred_language=language, **fields
        )

    return make


@pytest.fixture
def owner(make_user: Callable[..., User]) -> User:
    """The first owner, created with ``createsuperuser`` (D13), so staff."""
    return make_user("jacek@example.com", "Jacek", is_staff=True)


@pytest.fixture
def apartment(owner: User) -> Apartment:
    return Apartment.objects.create(owner=owner, name="Na Krzywka")


@pytest.fixture
def rooms(apartment: Apartment) -> list[Room]:
    """The three rooms of the 2026 sheet (weights 44.18 % / 29.71 % / 26.11 %)."""
    return [
        Room.objects.create(
            apartment=apartment, name=f"Pokój {i}", cost_weight=Decimal(weight), sort_order=i
        )
        for i, weight in enumerate(["0.4418", "0.2971", "0.2611"], start=1)
    ]


@pytest.fixture
def make_tenancy(apartment: Apartment) -> Callable[..., Tenancy]:
    def make(
        user: User,
        room: Room,
        start: date = date(2026, 1, 1),
        end: date | None = None,
        status: str = Tenancy.Status.ACTIVE,
    ) -> Tenancy:
        role = Tenancy.Role.OWNER_RESIDENT if user.pk == apartment.owner_id else Tenancy.Role.TENANT
        return Tenancy.objects.create(
            apartment=apartment,
            room=room,
            user=user,
            role=role,
            start_date=start,
            end_date=end,
            status=status,
        )

    return make


@pytest.fixture
def api(db: None) -> Callable[[User], Client]:
    """``api(user)``: a new test client with a session of that user."""

    def login(user: User) -> Client:
        client = Client()
        client.force_login(user)
        return client

    return login


@pytest.fixture
def offer(db: None) -> Callable[..., Any]:
    """``offer(client, apartment_id, person)``: the owner offers the apartment with the code
    from his mail; returns the answer, also the one refusing to send the code."""

    def send(client: Client, apartment_id: int, person: dict[str, str]) -> Any:
        base, json = f"/api/apartments/{apartment_id}", "application/json"
        asked = client.post(f"{base}/transfer-code/", {"email": person["email"]}, json)
        if asked.status_code != 204:
            return asked
        code = re.search(r"^(\d{4}) (\d{4})$", str(mail.outbox[-1].body), re.MULTILINE)
        assert code, mail.outbox[-1].body
        return client.post(f"{base}/transfer/", person | {"code": "".join(code.groups())}, json)

    return send


@pytest.fixture
def join(db: None) -> Callable[[str], User]:
    """``join(email)``: the person opens the link from the newest mail to that address."""

    def open_link(email: str) -> User:
        body = next(str(m.body) for m in reversed(mail.outbox) if m.to == [email])
        token = body.split("token=")[1].split()[0]
        response = Client().post(
            "/api/auth/verify-token/", {"token": token}, content_type="application/json"
        )
        assert response.status_code == 200, response.json()
        return User.objects.get(pk=response.json()["id"])

    return open_link
