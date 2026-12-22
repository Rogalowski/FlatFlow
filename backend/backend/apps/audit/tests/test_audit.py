"""The change log (G4 of stage 6) through the purchases API."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal as D
from typing import Any

import pytest
from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.audit.models import AuditEntry
from apps.expenses import services
from apps.expenses.models import SharedExpense
from apps.notifications.models import Notification

JSON = "application/json"


@pytest.fixture
def people(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> dict[str, User]:
    przemek = make_user("przemek@example.com", "Przemek")
    make_tenancy(owner, rooms[0])
    make_tenancy(przemek, rooms[1])
    return {"jacek": owner, "przemek": przemek}


def _log(client: Client, apartment: Apartment, query: str = "") -> list[dict[str, Any]]:
    response = client.get(f"/api/apartments/{apartment.pk}/audit/{query}")
    assert response.status_code == 200, response.json()
    results: list[dict[str, Any]] = response.json()["results"]
    return results


def test_purchases_leave_who_what_and_when_with_old_and_new_values(
    apartment: Apartment,
    people: dict[str, User],
    api: Callable[[User], Client],
    make_user: Callable[..., User],
) -> None:
    url = f"/api/apartments/{apartment.pk}/expenses/"
    przemek, jacek = api(people["przemek"]), api(people["jacek"])
    created = przemek.post(
        url, {"expense_date": "2026-03-02", "amount": "25.5", "description": "Płyn"}, JSON
    ).json()
    # The same amount written differently is no change; only the description changed
    przemek.patch(
        f"{url}{created['id']}/", {"amount": "25.50", "description": "Płyn do naczyń"}, JSON
    )
    przemek.patch(f"{url}{created['id']}/", {"amount": "25.50"}, JSON)  # nothing: not logged
    jacek.patch(f"{url}{created['id']}/", {"amount": "30", "paid_by_id": people["jacek"].pk}, JSON)
    assert jacek.delete(f"{url}{created['id']}/").status_code == 204

    entries = _log(przemek, apartment)
    assert [(e["action"], e["actor_name"]) for e in entries] == [
        ("DELETED", "Jacek"),
        ("UPDATED", "Jacek"),
        ("UPDATED", "Przemek"),
        ("CREATED", "Przemek"),
    ]
    deleted, by_owner, renamed, made = entries
    assert made["changes"] == {
        "expense_date": [None, "2026-03-02"],
        "amount": [None, "25.50"],
        "description": [None, "Płyn"],
        "paid_by_id": [None, people["przemek"].pk],
        "billing_year": [None, 2026],
        "entry_type": [None, "PURCHASE"],
    }
    assert renamed["changes"] == {"description": ["Płyn", "Płyn do naczyń"]}
    assert by_owner["changes"] == {
        "amount": ["25.50", "30.00"],
        "paid_by_id": [people["przemek"].pk, people["jacek"].pk],
    }
    assert by_owner["people"] == {
        str(people["jacek"].pk): "Jacek",
        str(people["przemek"].pk): "Przemek",
    }
    # The deleted purchase stays readable: its label and the values it had
    assert deleted["object_label"] == "Płyn do naczyń"
    assert deleted["object_id"] == created["id"]
    assert deleted["changes"]["amount"] == ["30.00", None]
    assert {e["module"] for e in entries} == {"EXPENSES"}

    assert len(_log(przemek, apartment, f"?object_id={created['id']}&action=UPDATED")) == 2
    assert _log(przemek, apartment, "?module=MAINTENANCE") == []
    assert (
        api(make_user("obcy@example.com")).get(f"/api/apartments/{apartment.pk}/audit/").status_code
        == 404
    )


def test_equalization_and_rollover_are_logged_as_the_owner(
    apartment: Apartment, owner: User, people: dict[str, User]
) -> None:
    def bought(amount: str) -> None:
        SharedExpense.objects.create(
            apartment=apartment,
            paid_by=owner,
            created_by=owner,
            expense_date=date(2026, 3, 1),
            billing_year=2026,
            amount=D(amount),
        )

    bought("50.00")
    services.equalize_join(apartment, owner, people["przemek"].pk, 2026, date(2026, 12, 15))
    bought("20.00")
    services.rollover_year(apartment, owner, 2026, date(2026, 12, 15))
    entries = list(AuditEntry.objects.filter(apartment=apartment))
    assert [
        (e.action, e.actor, e.changes["entry_type"][1], e.changes["amount"][1]) for e in entries
    ] == [
        ("CREATED", owner, "YEAR_ROLLOVER", "20.00"),
        ("CREATED", owner, "JOIN_EQUALIZATION", "50.00"),
    ]


def test_the_log_comes_in_pages(
    apartment: Apartment, people: dict[str, User], api: Callable[[User], Client]
) -> None:
    client = api(people["przemek"])
    url = f"/api/apartments/{apartment.pk}/expenses/"
    for i in range(5):
        client.post(url, {"expense_date": "2026-03-02", "amount": str(i + 1)}, JSON)
    first = client.get(f"/api/apartments/{apartment.pk}/audit/?page_size=3").json()
    second = client.get(first["next"]).json()
    amounts = [e["changes"]["amount"][1] for e in first["results"] + second["results"]]
    assert amounts == ["5.00", "4.00", "3.00", "2.00", "1.00"]
    assert second["next"] is None


def test_every_change_tells_the_other_members_in_app(
    apartment: Apartment,
    rooms: list[Room],
    people: dict[str, User],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    """G5 of stage 6: the owner and today's residents but the author; never the former ones."""
    ann = make_user("ann@example.com", "Ann", language="en")
    make_tenancy(ann, rooms[2])
    gone = make_user("gone@example.com", "Gone")
    make_tenancy(gone, rooms[2], end=date(2026, 1, 31), status=Tenancy.Status.ARCHIVED)
    url = f"/api/apartments/{apartment.pk}/expenses/"
    przemek = api(people["przemek"])
    made = przemek.post(
        url, {"expense_date": "2026-03-02", "amount": "25.50", "description": "Płyn"}, JSON
    ).json()
    # A new purchase is told as before (EXPENSE_ADDED with the queue), not twice
    assert not Notification.objects.filter(event_type="ACTIVITY").exists()

    przemek.patch(f"{url}{made['id']}/", {"amount": "30"}, JSON)
    told = Notification.objects.filter(event_type="ACTIVITY")
    assert {n.recipient for n in told} == {people["jacek"], ann}
    polish = told.get(recipient=people["jacek"])
    english = told.get(recipient=ann)
    assert polish.title == "Przemek: zmiana w zakupach \N{EN DASH} Płyn"
    assert polish.body == "Kwota: 25,50 zł → 30,00 zł"
    assert english.title == "Przemek: shopping entry changed \N{EN DASH} Płyn"
    assert english.body == "Amount: 25.50 PLN → 30.00 PLN"
    assert (polish.action_url, polish.email_sent) == (f"/apartments/{apartment.pk}/expenses", False)
    assert polish.related_object_id == made["id"]

    api(people["jacek"]).delete(f"{url}{made['id']}/")
    deleted = Notification.objects.get(event_type="ACTIVITY", recipient=people["przemek"])
    assert deleted.title == "Jacek: usunięty zakup \N{EN DASH} Płyn"
    assert "Kwota: 30,00 zł" in deleted.body
    assert not Notification.objects.filter(recipient=gone).exists()


def test_closing_the_year_is_one_notice_not_one_per_person(
    apartment: Apartment, owner: User, people: dict[str, User]
) -> None:
    SharedExpense.objects.create(
        apartment=apartment,
        paid_by=owner,
        created_by=owner,
        expense_date=date(2026, 3, 1),
        billing_year=2026,
        amount=D("50.00"),
    )
    services.rollover_year(apartment, owner, 2026, date(2026, 12, 15))
    told = Notification.objects.filter(event_type="ACTIVITY")
    assert [(n.recipient, n.title) for n in told] == [
        (people["przemek"], "Jacek: zamknięty rok zakupów \N{EN DASH} 2026 → 2027")
    ]
    # Creating an equalization tells the others with what it did
    Notification.objects.all().delete()
    services.equalize_join(apartment, owner, people["przemek"].pk, 2027, date(2027, 1, 5))
    notice = Notification.objects.get(event_type="ACTIVITY")
    assert notice.title.startswith("Jacek: nowy wpis w zakupach")
    assert "Rodzaj: Wyrównanie startowe" in notice.body
