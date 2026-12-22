from collections.abc import Callable
from datetime import date

from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.maintenance.models import MaintenanceItem
from apps.maintenance.services import state
from apps.notifications.models import Notification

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
    # A link that would run a script in the page: only http(s) is a link (B13 of stage 9)
    for bad in ("javascript:alert(1)", "data:text/html,<script>1</script>"):
        refused = jacek.post(url, {"name": "X", "purchase_url": bad}, content_type=JSON)
        assert refused.status_code == 422, bad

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


def test_every_change_and_completion_is_in_the_log(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    url = f"/api/apartments/{apartment.pk}/maintenance/"
    jacek = api(owner)
    kamil = make_user("kamil@example.com", "Kamil")
    make_tenancy(kamil, rooms[1])
    tenant = api(kamil)
    item = jacek.post(url, {"name": "Filtr", "interval_days": 90}, content_type=JSON).json()
    tenant.post(f"{url}{item['id']}/mark-done/", {"done_on": "2026-10-01"}, content_type=JSON)
    MaintenanceItem.objects.filter(pk=item["id"]).update(last_notified_at=timezone.now())
    # The owner corrects the date by hand: the reminders start again as after "done"
    jacek.patch(f"{url}{item['id']}/", {"last_done_date": "2026-10-02"}, content_type=JSON)
    assert MaintenanceItem.objects.get(pk=item["id"]).last_notified_at is None
    jacek.delete(f"{url}{item['id']}/")

    log = tenant.get(f"/api/apartments/{apartment.pk}/audit/?module=MAINTENANCE").json()
    assert [(e["action"], e["actor_name"], e["object_label"]) for e in log["results"]] == [
        ("DELETED", "Jacek", "Filtr"),
        ("UPDATED", "Jacek", "Filtr"),
        ("DONE", "Kamil", "Filtr"),
        ("CREATED", "Jacek", "Filtr"),
    ]
    deleted, corrected, done, created = log["results"]
    assert done["changes"] == {"done_on": [None, "2026-10-01"]}
    assert corrected["changes"] == {"last_done_date": ["2026-10-01", "2026-10-02"]}
    assert created["changes"]["interval_days"] == [None, 90]
    assert deleted["changes"]["last_done_date"] == ["2026-10-02", None]
    history = tenant.get(
        f"/api/apartments/{apartment.pk}/audit/?module=MAINTENANCE&object_id={item['id']}&action=DONE"
    ).json()["results"]
    assert [e["changes"]["done_on"][1] for e in history] == ["2026-10-01"]
    # ... and the others were told In-App (G5): the owner of the completion, Kamil of the rest
    told = Notification.objects.filter(event_type="ACTIVITY").order_by("id")
    assert [(n.recipient.display_name, n.title) for n in told] == [
        ("Kamil", "Jacek: nowa pozycja serwisu \N{EN DASH} Filtr"),
        ("Jacek", "Kamil: wykonano \N{EN DASH} Filtr"),
        ("Kamil", "Jacek: zmiana w serwisie \N{EN DASH} Filtr"),
        ("Kamil", "Jacek: usunięta pozycja serwisu \N{EN DASH} Filtr"),
    ]
    assert told[1].body == "Data wykonania: 01.10.2026"
