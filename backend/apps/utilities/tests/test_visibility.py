"""What a resident sees of the others' bills (R1-R3 of stage 8): nothing, their utilities, or
also their rents; the owner chooses per apartment."""

from collections.abc import Callable
from decimal import Decimal as D
from types import SimpleNamespace
from typing import Any

import pytest
from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.utilities.tests.test_billing import add_entry, media, new_period, periods_url, publish

__all__ = ["media"]
JSON = "application/json"
ALWAYS = {
    "tenancy_id",
    "user_id",
    "display_name",
    "color_hex",
    "days_present",
    "room_weight_snapshot",
    "effective_weight_snapshot",
    "excluded_services",
    "media_breakdown",
    "media_total",
}
RENTS = {
    "rent_amount",
    "manual_adjustment",
    "grand_total",
    "amount_paid",
    "remaining_amount",
    "payment_status",
}


@pytest.fixture
def house(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> dict[str, Any]:
    """Jacek (owner, resident), Kamil (rent 1000) and Ola (rent 900); August published with
    Internet (20 zł each) and the rents."""
    kamil = make_user("kamil@example.com", "Kamil")
    ola = make_user("ola@example.com", "Ola")
    make_tenancy(owner, rooms[0])
    stays = {"kamil": make_tenancy(kamil, rooms[1]), "ola": make_tenancy(ola, rooms[2])}
    Tenancy.objects.filter(pk=stays["kamil"].pk).update(monthly_rent=D("1000.00"))
    Tenancy.objects.filter(pk=stays["ola"].pk).update(monthly_rent=D("900.00"))
    jacek = api(owner)
    august = new_period(jacek, apartment, month=8, include_rent=True)
    add_entry(jacek, apartment, august, utility_service_id=media.internet.pk)
    assert publish(jacek, apartment, august).status_code == 200
    return {"jacek": owner, "kamil": kamil, "ola": ola, "stays": stays, "august": august}


def detail(client: Client, apartment: Apartment, period: dict[str, Any]) -> dict[str, Any]:
    response = client.get(f"{periods_url(apartment)}{period['id']}/")
    assert response.status_code == 200, response.json()
    return dict(response.json())


def choose(apartment: Apartment, owner_client: Client, value: str) -> None:
    url = f"/api/apartments/{apartment.pk}/"
    response = owner_client.patch(url, {"residents_see": value}, content_type=JSON)
    assert (response.status_code, response.json()["residents_see"]) == (200, value)


def test_nobody_else_by_default_and_the_owner_sees_all_in_shares(
    apartment: Apartment, house: dict[str, Any], api: Callable[[User], Client]
) -> None:
    kamil = detail(api(house["kamil"]), apartment, house["august"])
    assert ([s["display_name"] for s in kamil["shares"]], kamil["other_shares"]) == (["Kamil"], [])
    owner = detail(api(house["jacek"]), apartment, house["august"])
    assert (len(owner["shares"]), owner["other_shares"]) == (3, [])
    rents = {
        t["display_name"]: t["monthly_rent"] for t in tenancies(api(house["kamil"]), apartment)
    }
    assert rents == {"Jacek": None, "Kamil": "1000.00", "Ola": None}


def tenancies(client: Client, apartment: Apartment) -> list[dict[str, Any]]:
    return list(client.get(f"/api/apartments/{apartment.pk}/tenancies/").json())


def test_shares_show_the_others_utilities_without_their_rents(
    apartment: Apartment, house: dict[str, Any], api: Callable[[User], Client]
) -> None:
    jacek, kamil = api(house["jacek"]), api(house["kamil"])
    choose(apartment, jacek, "SHARES")
    others = detail(kamil, apartment, house["august"])["other_shares"]
    assert [s["display_name"] for s in others] == ["Jacek", "Ola"]
    for share in others:
        assert set(share) == ALWAYS | RENTS
        assert share["media_total"] == "20.00"
        assert {key: share[key] for key in RENTS} == dict.fromkeys(RENTS)
    rents = {t["display_name"]: t["monthly_rent"] for t in tenancies(kamil, apartment)}
    assert rents["Ola"] is None
    # The others' bills stay private: share, QR code and PDF
    ola_share = next(
        s for s in detail(jacek, apartment, house["august"])["shares"] if s["display_name"] == "Ola"
    )
    for path in ("", "payment-qr/", "export-pdf/"):
        assert kamil.get(f"/api/shares/{ola_share['id']}/{path}").status_code == 404


def test_shares_and_rents_show_the_others_totals_and_rents(
    apartment: Apartment, house: dict[str, Any], api: Callable[[User], Client]
) -> None:
    choose(apartment, api(house["jacek"]), "SHARES_AND_RENTS")
    kamil = api(house["kamil"])
    others = {
        s["display_name"]: s for s in detail(kamil, apartment, house["august"])["other_shares"]
    }
    ola = others["Ola"]
    assert set(ola) == ALWAYS | RENTS
    assert (ola["rent_amount"], ola["grand_total"], ola["payment_status"]) == (
        "900.00",
        "920.00",
        "UNPAID",
    )
    assert others["Jacek"]["rent_amount"] == "0.00"  # the owner pays no rent to himself
    rents = {t["display_name"]: t["monthly_rent"] for t in tenancies(kamil, apartment)}
    assert rents == {"Jacek": None, "Kamil": "1000.00", "Ola": "900.00"}


def test_a_former_resident_sees_the_others_of_his_months_only(
    apartment: Apartment,
    house: dict[str, Any],
    owner: User,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    jacek = api(owner)
    choose(apartment, jacek, "SHARES")
    stay = house["stays"]["ola"]
    url = f"/api/apartments/{apartment.pk}/tenancies/{stay.pk}/archive/"
    assert jacek.post(url, {"end_date": "2026-08-31"}, content_type=JSON).status_code == 200
    ola = api(house["ola"])
    others = detail(ola, apartment, house["august"])["other_shares"]
    assert [s["display_name"] for s in others] == ["Jacek", "Kamil"]
    assert others[0]["grand_total"] is None
    stranger = api(make_user("obcy@example.com"))
    assert stranger.get(f"{periods_url(apartment)}{house['august']['id']}/").status_code == 404


def test_only_the_owner_chooses_and_only_known_values(
    apartment: Apartment, house: dict[str, Any], api: Callable[[User], Client]
) -> None:
    url = f"/api/apartments/{apartment.pk}/"
    refused = api(house["kamil"]).patch(url, {"residents_see": "SHARES"}, content_type=JSON)
    assert refused.status_code == 403
    jacek = api(house["jacek"])
    assert jacek.patch(url, {"residents_see": "ALL"}, content_type=JSON).status_code == 422
    assert jacek.get(url).json()["residents_see"] == "NONE"
    made = jacek.post("/api/apartments/", {"name": "Loft", "residents_see": "SHARES"}, JSON)
    assert made.json()["residents_see"] == "SHARES"
