from collections.abc import Callable

import pytest
from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.utilities.models import TenancyUtilityExclusion, UtilityService

JSON = "application/json"


@pytest.fixture
def internet(apartment: Apartment) -> UtilityService:
    return UtilityService.objects.create(
        apartment=apartment, code=UtilityService.Code.INTERNET, name="Internet", allow_opt_out=True
    )


@pytest.fixture
def kamil_stay(
    rooms: list[Room], make_user: Callable[..., User], make_tenancy: Callable[..., Tenancy]
) -> Tenancy:
    return make_tenancy(make_user("kamil@example.com", "Kamil"), rooms[1])


def url(tenancy: Tenancy, exclusion_id: int | None = None) -> str:
    base = f"/api/tenancies/{tenancy.pk}/exclusions/"
    return f"{base}{exclusion_id}/" if exclusion_id else base


def test_owner_opts_a_tenant_out_of_the_internet(
    owner: User, kamil_stay: Tenancy, internet: UtilityService, api: Callable[[User], Client]
) -> None:
    payload = {
        "utility_service_id": internet.pk,
        "valid_from": "2026-01-01",
        "reason": "Brak Wi-Fi",
    }
    response = api(owner).post(url(kamil_stay), payload, content_type=JSON)

    assert response.status_code == 201
    data = response.json()
    assert (data["utility_service_name"], data["valid_to"], data["reason"]) == (
        "Internet",
        None,
        "Brak Wi-Fi",
    )
    # The tenant sees his own exclusions
    listed = api(kamil_stay.user).get(url(kamil_stay)).json()
    assert [e["id"] for e in listed] == [data["id"]]


def test_only_utilities_that_allow_opting_out(
    apartment: Apartment, owner: User, kamil_stay: Tenancy, api: Callable[[User], Client]
) -> None:
    gas = UtilityService.objects.create(apartment=apartment, code="GAS", name="Gaz")
    payload = {"utility_service_id": gas.pk, "valid_from": "2026-01-01"}
    response = api(owner).post(url(kamil_stay), payload, content_type=JSON)
    assert response.json()["code"] == "opt_out_not_allowed"


def test_utility_of_another_apartment_is_not_found(
    owner: User, kamil_stay: Tenancy, api: Callable[[User], Client]
) -> None:
    other = Apartment.objects.create(owner=owner, name="Loft")
    foreign = UtilityService.objects.create(
        apartment=other, code="INTERNET", name="Internet", allow_opt_out=True
    )
    payload = {"utility_service_id": foreign.pk, "valid_from": "2026-01-01"}
    assert api(owner).post(url(kamil_stay), payload, content_type=JSON).status_code == 404


def test_ranges_of_one_utility_cannot_overlap(
    owner: User, kamil_stay: Tenancy, internet: UtilityService, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    first = {
        "utility_service_id": internet.pk,
        "valid_from": "2026-01-01",
        "valid_to": "2026-03-31",
    }
    assert client.post(url(kamil_stay), first, content_type=JSON).status_code == 201

    overlapping = {"utility_service_id": internet.pk, "valid_from": "2026-03-31"}
    response = client.post(url(kamil_stay), overlapping, content_type=JSON)
    assert response.json()["code"] == "exclusion_overlap"

    later = {"utility_service_id": internet.pk, "valid_from": "2026-04-01"}
    assert client.post(url(kamil_stay), later, content_type=JSON).status_code == 201


def test_owner_edits_and_deletes_an_exclusion(
    owner: User, kamil_stay: Tenancy, internet: UtilityService, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    exclusion = TenancyUtilityExclusion.objects.create(
        tenancy=kamil_stay, utility_service=internet, valid_from="2026-01-01"
    )

    response = client.patch(
        url(kamil_stay, exclusion.pk), {"valid_to": "2026-06-30"}, content_type=JSON
    )
    assert response.json()["valid_to"] == "2026-06-30"
    response = client.patch(
        url(kamil_stay, exclusion.pk), {"valid_to": "2025-12-31"}, content_type=JSON
    )
    assert response.json()["code"] == "invalid_dates"

    assert client.delete(url(kamil_stay, exclusion.pk)).status_code == 204
    assert not TenancyUtilityExclusion.objects.exists()


def test_permissions(
    rooms: list[Room],
    kamil_stay: Tenancy,
    internet: UtilityService,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    payload = {"utility_service_id": internet.pk, "valid_from": "2026-01-01"}
    # The tenant cannot opt himself out
    assert api(kamil_stay.user).post(url(kamil_stay), payload, content_type=JSON).status_code == 403
    # A co-tenant cannot see someone else's exclusions
    mikolaj = make_user("mikolaj@example.com")
    make_tenancy(mikolaj, rooms[2])
    assert api(mikolaj).get(url(kamil_stay)).status_code == 403
    # A stranger does not learn that the tenancy exists
    assert api(make_user("obcy@example.com")).get(url(kamil_stay)).status_code == 404


def test_exclusion_of_another_stay_is_not_found(
    owner: User,
    rooms: list[Room],
    kamil_stay: Tenancy,
    internet: UtilityService,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    other_stay = make_tenancy(make_user("mikolaj@example.com"), rooms[2])
    exclusion = TenancyUtilityExclusion.objects.create(
        tenancy=other_stay, utility_service=internet, valid_from="2026-01-01"
    )
    client = api(owner)
    assert (
        client.patch(url(kamil_stay, exclusion.pk), {"reason": "x"}, content_type=JSON).status_code
        == 404
    )
    assert client.delete(url(kamil_stay, exclusion.pk)).status_code == 404
