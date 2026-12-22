from collections.abc import Callable
from datetime import date
from decimal import Decimal

from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy

JSON = "application/json"


def rooms_url(apartment: Apartment) -> str:
    return f"/api/apartments/{apartment.pk}/rooms/"


def weights(client: Client, apartment: Apartment) -> list[str]:
    return [room["cost_weight"] for room in client.get(rooms_url(apartment)).json()]


def test_owner_creates_updates_and_deletes_a_room(
    apartment: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    response = client.post(
        rooms_url(apartment),
        {
            "name": "Pokój 1",
            "cost_weight": "0.4418",
            "area_m2": "15.50",
            "base_rent_monthly": "1200",
        },
        content_type=JSON,
    )
    assert response.status_code == 201
    room = response.json()
    assert (room["cost_weight"], room["area_m2"], room["base_rent_monthly"]) == (
        "0.4418",
        "15.50",
        "1200.00",
    )

    url = f"{rooms_url(apartment)}{room['id']}/"
    response = client.patch(url, {"area_m2": None, "name": "Duży"}, content_type=JSON)
    assert (response.json()["area_m2"], response.json()["name"]) == (None, "Duży")
    assert client.delete(url).status_code == 204
    assert not Room.objects.exists()


def test_json_numbers_are_read_as_exact_decimals(
    apartment: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    body = '{"name": "Pokój", "cost_weight": 0.2971, "base_rent_monthly": 1150.1}'
    response = client.post(rooms_url(apartment), body, content_type=JSON)
    assert response.status_code == 201
    room = Room.objects.get()
    assert room.cost_weight == Decimal("0.2971")
    assert room.base_rent_monthly == Decimal("1150.10")

    too_precise = '{"name": "Pokój", "cost_weight": 0.29711}'
    assert client.post(rooms_url(apartment), too_precise, content_type=JSON).status_code == 422


def test_manual_weights_cannot_exceed_one(
    apartment: Apartment, rooms: list[Room], owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    response = client.post(
        rooms_url(apartment), {"name": "Strych", "cost_weight": "0.0001"}, content_type=JSON
    )
    assert response.status_code == 400
    assert response.json()["code"] == "room_weights_exceed_one"
    assert Room.objects.count() == 3

    url = f"{rooms_url(apartment)}{rooms[0].pk}/"
    assert client.patch(url, {"cost_weight": "0.5"}, content_type=JSON).status_code == 400
    rooms[0].refresh_from_db()
    assert rooms[0].cost_weight == Decimal("0.4418")

    # An inactive room does not count
    client.patch(url, {"is_active": False}, content_type=JSON)
    assert client.patch(url, {"cost_weight": "0.5"}, content_type=JSON).status_code == 200


def test_area_based_weights_share_what_manual_weights_leave(
    apartment: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    for name, area in (("A", "12"), ("B", "10"), ("C", "8")):
        payload = {"name": name, "area_m2": area, "auto_weight_from_area": True}
        assert client.post(rooms_url(apartment), payload, content_type=JSON).status_code == 201
    # 12/30, 10/30, 8/30 at 0.0001: the spare unit goes to C (remainder .67 > .33)
    assert weights(client, apartment) == ["0.4000", "0.3333", "0.2667"]

    payload = {"name": "D", "cost_weight": "0.1000", "sort_order": 9}
    client.post(rooms_url(apartment), payload, content_type=JSON)
    assert weights(client, apartment) == ["0.3600", "0.3000", "0.2400", "0.1000"]


def test_area_based_weight_needs_an_area(
    apartment: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    payload = {"name": "A", "auto_weight_from_area": True}
    response = api(owner).post(rooms_url(apartment), payload, content_type=JSON)
    assert response.json()["code"] == "area_required"


def test_participant_sees_only_their_room(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    kamil = make_user("kamil@example.com")
    make_tenancy(kamil, rooms[1])
    client = api(kamil)
    assert [room["id"] for room in client.get(rooms_url(apartment)).json()] == [rooms[1].pk]
    payload = {"name": "X"}
    assert client.post(rooms_url(apartment), payload, content_type=JSON).status_code == 403


def test_room_with_tenancies_is_kept_and_occupied_room_stays_active(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    stay = make_tenancy(owner, rooms[0])
    client = api(owner)
    url = f"{rooms_url(apartment)}{rooms[0].pk}/"
    response = client.delete(url)
    assert response.status_code == 409
    assert response.json()["code"] == "room_in_use"

    # An occupied room keeps counting in the weights: it cannot be deactivated
    response = client.patch(url, {"is_active": False}, content_type=JSON)
    assert response.json()["code"] == "room_in_use"

    Tenancy.objects.filter(pk=stay.pk).update(
        status=Tenancy.Status.ARCHIVED, end_date=date(2026, 3, 31)
    )
    assert client.patch(url, {"is_active": False}, content_type=JSON).json()["is_active"] is False


def test_rooms_of_another_apartment_are_not_found(
    apartment: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    other = Apartment.objects.create(owner=owner, name="Loft")
    foreign = Room.objects.create(apartment=other, name="X")
    client = api(owner)
    url = f"{rooms_url(apartment)}{foreign.pk}/"
    assert client.patch(url, {"name": "Y"}, content_type=JSON).status_code == 404
    assert client.delete(url).status_code == 404
