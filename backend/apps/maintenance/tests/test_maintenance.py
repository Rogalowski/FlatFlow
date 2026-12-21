from collections.abc import Callable
from datetime import date

from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.maintenance.models import MaintenanceItem
from apps.maintenance.services import state

JSON = "application/json"


def test_state_of_an_item() -> None:
    item = MaintenanceItem(name="Filtr", last_done_date=date(2026, 7, 7), interval_days=90)
    assert [
        state(item, day) for day in (date(2026, 9, 27), date(2026, 9, 28), date(2026, 10, 6))
    ] == ["OK", "DUE_SOON", "OVERDUE"]
    assert (
        state(MaintenanceItem(name="AirWick", last_done_date=date(2026, 9, 3)), date(2026, 12, 1))
        == "NO_SCHEDULE"
    )


def test_owner_manages_items_and_a_tenant_marks_one_done(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    url = f"/api/apartments/{apartment.pk}/maintenance/"
    jacek = api(owner)
    created = jacek.post(
        url,
        {
            "name": "Filtr wody AQUAPHOR A5 MG",
            "last_done_date": "2026-07-07",
            "interval_days": 90,
            "purchase_url": "https://example.com/filtr",
        },
        content_type=JSON,
    )
    assert created.status_code == 201
    item = created.json()
    assert (item["next_due_date"], item["purchase_url"]) == (
        "2026-10-05",
        "https://example.com/filtr",
    )
    assert (
        jacek.post(url, {"name": "X", "purchase_url": "not a url"}, content_type=JSON).status_code
        == 422
    )

    kamil = make_user("kamil@example.com")
    make_tenancy(kamil, rooms[1])
    tenant = api(kamil)
    assert tenant.post(url, {"name": "Y"}, content_type=JSON).status_code == 403
    assert (
        tenant.patch(f"{url}{item['id']}/", {"interval_days": 30}, content_type=JSON).status_code
        == 403
    )
    done = tenant.post(
        f"{url}{item['id']}/mark-done/", {"done_on": "2026-10-01"}, content_type=JSON
    ).json()
    assert (done["last_done_date"], done["next_due_date"]) == ("2026-10-01", "2026-12-30")
    patched = jacek.patch(
        f"{url}{item['id']}/", {"interval_days": None, "vendor_info": "Sklep"}, content_type=JSON
    ).json()
    assert (patched["state"], patched["vendor_info"]) == ("NO_SCHEDULE", "Sklep")
    assert jacek.delete(f"{url}{item['id']}/").status_code == 204
