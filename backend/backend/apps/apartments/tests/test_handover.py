"""Spec test 5: handover of a room and cutting the former tenant off after settlement."""

from collections.abc import Callable
from datetime import date

import pytest
from django.core import mail
from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy

JSON = "application/json"


def tenancy_url(tenancy: Tenancy) -> str:
    return f"/api/apartments/{tenancy.apartment_id}/tenancies/{tenancy.pk}/"


def request_link(email: str) -> int:
    response = Client().post("/api/auth/request-link/", {"email": email}, content_type=JSON)
    return int(response.status_code)


@pytest.fixture
def kamil(make_user: Callable[..., User]) -> User:
    return make_user("kamil@example.com", "Kamil")


@pytest.fixture
def kamil_stay(kamil: User, rooms: list[Room], make_tenancy: Callable[..., Tenancy]) -> Tenancy:
    return make_tenancy(kamil, rooms[1], date(2026, 1, 1))


def test_spec5_handover_and_revoked_access(
    apartment: Apartment,
    owner: User,
    kamil: User,
    kamil_stay: Tenancy,
    api: Callable[[User], Client],
) -> None:
    owner_client = api(owner)
    kamil_client = api(kamil)
    apartment_url = f"/api/apartments/{apartment.pk}/"
    handover = {
        "end_date": "2026-09-30",
        "email": "przemek@example.com",
        "display_name": "Przemek",
        "last_name": "Nowak",
        "phone": "+48600100200",
    }

    response = owner_client.post(f"{tenancy_url(kamil_stay)}replace/", handover, content_type=JSON)

    assert response.status_code == 201
    archived, created = response.json()["archived"], response.json()["created"]
    assert (archived["status"], archived["end_date"]) == ("ARCHIVED", "2026-09-30")
    assert (created["display_name"], created["start_date"]) == ("Przemek", "2026-10-01")
    assert created["room_id"] == archived["room_id"] == kamil_stay.room_id
    assert mail.outbox[0].to == ["przemek@example.com"]

    # Archived but not cut off yet: Kamil still sees his history
    assert kamil_client.get(apartment_url).status_code == 200

    response = owner_client.post(
        f"{tenancy_url(kamil_stay)}revoke-access/", {"revoked": True}, content_type=JSON
    )
    assert response.status_code == 200
    assert response.json()["access_revoked"] is True
    assert response.json()["access_revoked_at"] is not None

    # No other apartment: his sessions end and he cannot get a Magic Link
    assert kamil_client.get(apartment_url).status_code == 401
    mail.outbox.clear()
    assert request_link(kamil.email) == 204
    assert mail.outbox == []
    # A session obtained in any other way still gets 403 for the apartment
    kamil.refresh_from_db()  # the revoke gave him a new session hash
    response = api(kamil).get(apartment_url)
    assert response.status_code == 403
    assert response.json()["code"] == "access_revoked"


def test_spec5_link_issued_before_revoking_no_longer_works(
    apartment: Apartment,
    owner: User,
    kamil: User,
    kamil_stay: Tenancy,
    api: Callable[[User], Client],
) -> None:
    owner_client = api(owner)
    owner_client.post(
        f"{tenancy_url(kamil_stay)}archive/", {"end_date": "2026-09-30"}, content_type=JSON
    )
    assert request_link(kamil.email) == 204
    token = str(mail.outbox[-1].body).split("token=")[1].split()[0]

    owner_client.post(
        f"{tenancy_url(kamil_stay)}revoke-access/", {"revoked": True}, content_type=JSON
    )

    response = Client().post("/api/auth/verify-token/", {"token": token}, content_type=JSON)
    assert response.status_code == 403
    assert response.json()["code"] == "access_revoked"


def test_spec5_tenant_of_another_apartment_keeps_that_access(
    apartment: Apartment,
    owner: User,
    kamil: User,
    kamil_stay: Tenancy,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    other_owner = make_user("ola@example.com", "Ola")
    other = Apartment.objects.create(owner=other_owner, name="Loft")
    room = Room.objects.create(apartment=other, name="A")
    Tenancy.objects.create(
        apartment=other,
        room=room,
        user=kamil,
        role=Tenancy.Role.TENANT,
        start_date=date(2026, 10, 1),
        status=Tenancy.Status.ACTIVE,
    )
    owner_client = api(owner)
    kamil_client = api(kamil)
    owner_client.post(
        f"{tenancy_url(kamil_stay)}archive/", {"end_date": "2026-09-30"}, content_type=JSON
    )
    owner_client.post(
        f"{tenancy_url(kamil_stay)}revoke-access/", {"revoked": True}, content_type=JSON
    )

    response = kamil_client.get(f"/api/apartments/{apartment.pk}/")
    assert response.status_code == 403
    assert response.json()["code"] == "access_revoked"
    assert kamil_client.get(f"/api/apartments/{other.pk}/").status_code == 200
    assert [a["id"] for a in kamil_client.get("/api/apartments/").json()] == [other.pk]
    assert request_link(kamil.email) == 204
    assert len(mail.outbox) == 1


def test_spec5_access_can_be_restored(
    owner: User, kamil: User, kamil_stay: Tenancy, api: Callable[[User], Client]
) -> None:
    owner_client = api(owner)
    url = f"{tenancy_url(kamil_stay)}revoke-access/"
    owner_client.post(
        f"{tenancy_url(kamil_stay)}archive/", {"end_date": "2026-09-30"}, content_type=JSON
    )
    owner_client.post(url, {"revoked": True}, content_type=JSON)

    response = owner_client.post(url, {"revoked": False}, content_type=JSON)

    assert (response.json()["access_revoked"], response.json()["access_revoked_at"]) == (
        False,
        None,
    )
    assert request_link(kamil.email) == 204
    assert len(mail.outbox) == 1


def test_spec5_only_archived_tenant_stays_can_be_cut_off(
    owner: User,
    kamil: User,
    kamil_stay: Tenancy,
    rooms: list[Room],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    owner_client = api(owner)
    response = owner_client.post(f"{tenancy_url(kamil_stay)}revoke-access/", {}, content_type=JSON)
    assert response.json()["code"] == "tenancy_not_archived"

    own = make_tenancy(
        owner, rooms[0], date(2025, 1, 1), date(2025, 12, 31), Tenancy.Status.ARCHIVED
    )
    response = owner_client.post(f"{tenancy_url(own)}revoke-access/", {}, content_type=JSON)
    assert response.json()["code"] == "owner_tenancy"

    response = api(kamil).post(f"{tenancy_url(kamil_stay)}revoke-access/", {}, content_type=JSON)
    assert response.status_code == 403
