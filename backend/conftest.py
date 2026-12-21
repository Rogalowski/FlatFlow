"""Shared fixtures: users, the "Na Krzywka" apartment with its three rooms, stays, API clients."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal

import pytest
from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy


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
