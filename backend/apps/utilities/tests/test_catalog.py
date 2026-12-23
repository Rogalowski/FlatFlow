from collections.abc import Callable
from typing import Any

import pytest
from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.utilities.models import BillingPeriod, TariffVersion, UtilityService

JSON = "application/json"
WATER = [{"name": "Woda", "component_type": "VARIABLE_UNIT", "unit_price_net": "15.62"}]


def base(apartment: Apartment) -> str:
    return f"/api/apartments/{apartment.pk}"


@pytest.fixture
def owner_client(owner: User, api: Callable[[User], Client]) -> Client:
    return api(owner)


@pytest.fixture
def water(apartment: Apartment) -> UtilityService:
    return UtilityService.objects.create(
        apartment=apartment, code="WATER", name="Woda", unit="m3", is_metered=True
    )


def tariff(client: Client, apartment: Apartment, service: UtilityService, **fields: Any) -> Any:
    payload = {
        "utility_service_id": service.pk,
        "name": "Woda",
        "valid_from": "2026-01-01",
        "vat_rate": "0",
        "split_method": "EQUAL",
        "components": WATER,
    } | fields
    return client.post(f"{base(apartment)}/tariffs/", payload, content_type=JSON)


def test_owner_manages_utilities(apartment: Apartment, owner_client: Client) -> None:
    url = f"{base(apartment)}/utilities/"
    internet = owner_client.post(url, {"code": "INTERNET", "name": "Internet"}, content_type=JSON)
    gas = owner_client.post(
        url, {"code": "GAS", "name": "Gaz", "is_metered": True}, content_type=JSON
    )
    assert internet.status_code == gas.status_code == 201
    assert (internet.json()["allow_opt_out"], gas.json()["allow_opt_out"]) == (True, False)

    response = owner_client.patch(f"{url}{gas.json()['id']}/", {"unit": "m3"}, content_type=JSON)
    assert response.json()["unit"] == "m3"
    assert owner_client.delete(f"{url}{internet.json()['id']}/").status_code == 204
    assert [u["name"] for u in owner_client.get(url).json()] == ["Gaz"]


def test_participant_reads_but_does_not_change_the_catalog(
    apartment: Apartment,
    rooms: list[Room],
    water: UtilityService,
    owner_client: Client,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    tariff(owner_client, apartment, water)
    kamil = make_user("kamil@example.com")
    make_tenancy(kamil, rooms[1])
    client = api(kamil)
    for path in ("utilities", "meters", "tariffs"):
        assert client.get(f"{base(apartment)}/{path}/").status_code == 200
    assert (
        client.get(f"{base(apartment)}/tariffs/").json()[0]["components"][0]["unit_price_net"]
        == "15.620000"
    )
    response = client.post(
        f"{base(apartment)}/utilities/", {"code": "GAS", "name": "G"}, content_type=JSON
    )
    assert response.status_code == 403
    assert tariff(client, apartment, water).status_code == 403
    stranger = api(make_user("obcy@example.com"))
    assert stranger.get(f"{base(apartment)}/tariffs/").status_code == 404


def test_meters_and_meter_replacement(
    apartment: Apartment, owner: User, water: UtilityService, owner_client: Client
) -> None:
    url = f"{base(apartment)}/meters/"
    first = owner_client.post(
        url, {"utility_service_id": water.pk, "name": "Wodomierz 1"}, content_type=JSON
    )
    assert first.status_code == 201
    replaced = owner_client.patch(
        f"{url}{first.json()['id']}/",
        {"is_active": False, "replaced_at": "2026-06-30"},
        content_type=JSON,
    )
    assert (replaced.json()["is_active"], replaced.json()["replaced_at"]) == (False, "2026-06-30")
    new = {
        "utility_service_id": water.pk,
        "name": "Wodomierz 1 (nowy)",
        "installed_at": "2026-07-01",
    }
    assert owner_client.post(url, new, content_type=JSON).status_code == 201

    other = Apartment.objects.create(owner=owner, name="Loft")
    foreign = UtilityService.objects.create(apartment=other, code="GAS", name="Gaz")
    response = owner_client.post(
        url, {"utility_service_id": foreign.pk, "name": "X"}, content_type=JSON
    )
    assert response.status_code == 404


def test_a_new_tariff_closes_the_open_one_and_dates_cannot_overlap(
    apartment: Apartment, water: UtilityService, owner_client: Client
) -> None:
    v1 = tariff(owner_client, apartment, water)
    v2 = tariff(owner_client, apartment, water, name="Woda v2", valid_from="2026-09-01")
    assert v1.status_code == v2.status_code == 201
    assert str(TariffVersion.objects.get(pk=v1.json()["id"]).valid_to) == "2026-08-31"

    response = tariff(
        owner_client, apartment, water, valid_from="2026-08-01", valid_to="2026-09-15"
    )
    assert response.status_code == 409
    assert response.json()["code"] == "tariff_overlap"
    # A template does not take part in the dating
    assert tariff(owner_client, apartment, water, is_template=True).status_code == 201


def test_tariff_components_are_replaced_and_validated(
    apartment: Apartment, water: UtilityService, owner_client: Client
) -> None:
    created = tariff(owner_client, apartment, water).json()
    url = f"{base(apartment)}/tariffs/{created['id']}/"
    components = [
        {"name": "Woda", "component_type": "VARIABLE_UNIT", "unit_price_net": "8.50"},
        {
            "name": "Ścieki",
            "component_type": "VARIABLE_UNIT",
            "unit_price_net": "7.12",
            "sort_order": 1,
        },
    ]
    response = owner_client.patch(url, {"components": components}, content_type=JSON)
    assert [c["unit_price_net"] for c in response.json()["components"]] == ["8.500000", "7.120000"]
    assert owner_client.patch(url, {"vat_rate": "1.5"}, content_type=JSON).status_code == 422
    assert owner_client.patch(url, {"split_method": "CUSTOM"}, content_type=JSON).status_code == 422
    for wrong in ([], components[:1] * 31):
        assert tariff(owner_client, apartment, water, components=wrong).status_code == 422


def test_tariff_of_a_published_period_is_frozen(
    apartment: Apartment, water: UtilityService, owner_client: Client
) -> None:
    created = tariff(owner_client, apartment, water).json()
    period = BillingPeriod.objects.create(
        apartment=apartment,
        year=2026,
        month=1,
        date_from="2026-01-01",
        date_to="2026-01-31",
        days_in_month=31,
        label="01/2026",
        status=BillingPeriod.Status.PUBLISHED,
    )
    period.entries.create(
        utility_service=water,
        tariff_version_id=created["id"],
        date_from="2026-01-01",
        date_to="2026-01-31",
        days_count=31,
    )
    url = f"{base(apartment)}/tariffs/{created['id']}/"
    response = owner_client.patch(url, {"vat_rate": "0.08"}, content_type=JSON)
    assert response.status_code == 409
    assert response.json()["code"] == "tariff_in_use"
    assert owner_client.delete(url).json()["code"] == "tariff_in_use"


def test_clone_to_the_future_and_to_another_apartment_of_the_owner(
    apartment: Apartment,
    owner: User,
    water: UtilityService,
    owner_client: Client,
    make_user: Callable[..., User],
) -> None:
    source = tariff(owner_client, apartment, water).json()
    url = f"{base(apartment)}/tariffs/{source['id']}/clone/"

    response = owner_client.post(
        url, {"valid_from": "2026-09-01", "name": "Woda v2"}, content_type=JSON
    )
    assert response.status_code == 201
    clone = response.json()
    assert (clone["name"], clone["valid_from"], clone["utility_service_id"]) == (
        "Woda v2",
        "2026-09-01",
        water.pk,
    )
    assert clone["components"][0]["unit_price_net"] == "15.620000"
    assert clone["id"] != source["id"]

    loft = Apartment.objects.create(owner=owner, name="Loft")
    loft_water = UtilityService.objects.create(apartment=loft, code="WATER", name="Woda")
    to_loft = {"valid_from": "2026-01-01", "utility_service_id": loft_water.pk}
    assert (
        owner_client.post(url, to_loft, content_type=JSON).json()["utility_service_id"]
        == loft_water.pk
    )

    foreign = Apartment.objects.create(owner=make_user("ola@example.com"), name="Obce")
    foreign_water = UtilityService.objects.create(apartment=foreign, code="WATER", name="Woda")
    to_foreign = {"valid_from": "2026-01-01", "utility_service_id": foreign_water.pk}
    assert owner_client.post(url, to_foreign, content_type=JSON).status_code == 404


def test_used_utility_cannot_be_deleted(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    owner_client: Client,
    make_tenancy: Callable[..., Tenancy],
) -> None:
    internet = UtilityService.objects.create(
        apartment=apartment, code="INTERNET", name="Net", allow_opt_out=True
    )
    tenancy = make_tenancy(owner, rooms[0])
    tenancy.exclusions.create(utility_service=internet, valid_from="2026-01-01")
    response = owner_client.delete(f"{base(apartment)}/utilities/{internet.pk}/")
    assert response.json()["code"] == "utility_in_use"


def test_a_template_clones_into_a_dated_tariff_and_a_frozen_one_can_be_closed(
    apartment: Apartment, water: UtilityService, owner_client: Client
) -> None:
    template = tariff(owner_client, apartment, water, is_template=True).json()
    response = owner_client.post(
        f"{base(apartment)}/tariffs/{template['id']}/clone/",
        {"valid_from": "2026-01-01"},
        content_type=JSON,
    )
    assert response.status_code == 201
    clone = response.json()
    assert clone["is_template"] is False

    period = BillingPeriod.objects.create(
        apartment=apartment,
        year=2026,
        month=1,
        date_from="2026-01-01",
        date_to="2026-01-31",
        days_in_month=31,
        label="01/2026",
        status=BillingPeriod.Status.PUBLISHED,
    )
    period.entries.create(
        utility_service=water,
        tariff_version_id=clone["id"],
        date_from="2026-01-01",
        date_to="2026-01-31",
        days_count=31,
    )
    url = f"{base(apartment)}/tariffs/{clone['id']}/"
    # Name and end date do not change the history; prices do
    response = owner_client.patch(
        url, {"valid_to": "2026-06-30", "name": "Woda 2026 H1"}, content_type=JSON
    )
    assert (response.status_code, response.json()["valid_to"]) == (200, "2026-06-30")
    assert (
        owner_client.patch(url, {"valid_from": "2026-02-01"}, content_type=JSON).status_code == 409
    )


def test_a_new_version_moves_the_draft_entries_it_covers(
    apartment: Apartment, water: UtilityService, owner_client: Client
) -> None:
    """G6 of stage 6: no ``tariff_not_valid`` left behind in drafts; published ones stay."""
    v1 = tariff(owner_client, apartment, water).json()

    def period(month: int, status: str) -> BillingPeriod:
        made = BillingPeriod.objects.create(
            apartment=apartment,
            year=2026,
            month=month,
            date_from=f"2026-{month:02}-01",
            date_to=f"2026-{month:02}-28",
            days_in_month=28,
            label=f"{month:02}/2026",
            status=status,
        )
        made.entries.create(
            utility_service=water,
            tariff_version_id=v1["id"],
            date_from=f"2026-{month:02}-01",
            date_to=f"2026-{month:02}-28",
            days_count=28,
        )
        return made

    published = period(8, BillingPeriod.Status.PUBLISHED)
    draft_before, draft_after = period(9, "DRAFT"), period(10, "DRAFT")
    draft_after.entries.update(calculated_cost_gross="50.00")
    template = tariff(owner_client, apartment, water, name="Szablon", is_template=True).json()
    pinned_template = period(11, "DRAFT")
    pinned_template.entries.update(tariff_version_id=template["id"])
    reopened = period(12, "DRAFT")  # published before: a correction keeps its rates
    BillingPeriod.objects.filter(pk=reopened.pk).update(published_at="2026-12-31T10:00:00Z")

    v2 = tariff(owner_client, apartment, water, name="Woda v2", valid_from="2026-10-01").json()
    pinned = {p.month: p.entries.get().tariff_version_id for p in BillingPeriod.objects.all()}
    assert pinned == {8: v1["id"], 9: v1["id"], 10: v2["id"], 11: template["id"], 12: v1["id"]}
    assert draft_after.entries.get().calculated_cost_gross is None  # stale until recalculated
    detail = owner_client.get(f"{base(apartment)}/billing-periods/{draft_after.pk}/").json()
    assert [w["code"] for w in detail["entries"][0]["warnings"]] == ["reading_missing"]
    assert published.status == "PUBLISHED" and draft_before.status == "DRAFT"
