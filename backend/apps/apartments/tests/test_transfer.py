"""Handing an apartment over to another owner (K5 of stage 7)."""

from collections.abc import Callable

import pytest
from django.core import mail
from django.test import Client

from apps.accounts.models import LinkRequest, User
from apps.apartments.models import Apartment, OwnershipTransfer, Room, Tenancy
from apps.notifications.models import Notification

JSON = "application/json"


def to(email: str) -> dict[str, str]:
    return {"email": email, "display_name": "Nowy"}


@pytest.fixture
def house(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> dict[str, User]:
    Apartment.objects.filter(pk=apartment.pk).update(
        bank_account_iban="PL61109010140000071219812874", blik_phone="+48600100200"
    )
    kamil = make_user("kamil@example.com", "Kamil")
    ola = make_user("ola@example.com", "Ola")
    make_tenancy(owner, rooms[0])
    make_tenancy(kamil, rooms[1])
    make_tenancy(ola, rooms[2])
    return {"jacek": owner, "kamil": kamil, "ola": ola}


def test_a_resident_accepts_and_becomes_the_owner(
    apartment: Apartment, house: dict[str, User], api: Callable[[User], Client]
) -> None:
    jacek, kamil = api(house["jacek"]), api(house["kamil"])
    url = f"/api/apartments/{apartment.pk}/transfer/"
    assert kamil.post(url, to("ola@example.com"), JSON).status_code == 403
    offer = jacek.post(url, to("kamil@example.com"), JSON)
    assert offer.status_code == 201, offer.json()
    transfer = offer.json()
    # The typed address, not the name of the account, until that person accepts
    assert (transfer["to_name"], transfer["status"]) == ("kamil@example.com", "PENDING")
    assert jacek.post(url, to("ola@example.com"), JSON).json()["code"] == "transfer_pending"
    notice = Notification.objects.get(recipient=house["kamil"], event_type="OWNERSHIP_OFFERED")
    assert notice.title == "Jacek proponuje Ci przejęcie mieszkania Na Krzywka"
    assert notice.email_sent
    got = kamil.get("/api/ownership-transfers/").json()
    assert [(t["id"], t["to_name"]) for t in got] == [(transfer["id"], "Kamil")]
    assert api(house["ola"]).get("/api/ownership-transfers/").json() == []

    # Only the recipient decides; the owner only withdraws
    respond = f"/api/ownership-transfers/{transfer['id']}/respond/"
    assert api(house["ola"]).post(respond, {"accept": True}, JSON).status_code == 404
    assert jacek.post(respond, {"accept": True}, JSON).status_code == 404
    accepted = kamil.post(respond, {"accept": True}, JSON)
    assert (accepted.json()["status"], accepted.json()["to_name"]) == ("ACCEPTED", "Kamil")

    apartment.refresh_from_db()
    assert apartment.owner == house["kamil"]
    assert (apartment.bank_account_iban, apartment.blik_phone) == ("", "")
    roles = dict(apartment.tenancies.values_list("user__display_name", "role"))
    assert roles == {"Jacek": "TENANT", "Kamil": "OWNER_RESIDENT", "Ola": "TENANT"}
    decided = Notification.objects.get(recipient=house["jacek"], event_type="OWNERSHIP_DECIDED")
    assert decided.title == "Kamil przejmuje mieszkanie Na Krzywka"
    told = Notification.objects.get(recipient=house["ola"], event_type="ACTIVITY")
    assert told.title == "Kamil: nowy właściciel mieszkania \N{EN DASH} Kamil"
    # The old owner lives here still: a resident now, no owner actions
    assert jacek.get(f"/api/apartments/{apartment.pk}/").json()["is_owner"] is False
    assert jacek.patch(f"/api/apartments/{apartment.pk}/", {"name": "X"}, JSON).status_code == 403


def test_a_new_address_needs_the_person_and_an_owner_outside_loses_access(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    jacek = api(owner)  # manages from outside: no stay of his own
    make_tenancy(make_user("kamil@example.com", "Kamil"), rooms[1])
    url = f"/api/apartments/{apartment.pk}/transfer/"
    assert jacek.post(url, to(owner.email), JSON).json()["code"] == "transfer_to_self"
    # Without a name always refused: the answer must not tell whether the address has an account
    for email in ("nowy@example.com", "kamil@example.com"):
        assert jacek.post(url, {"email": email}, JSON).status_code == 422
    person = {
        "email": "nowy@example.com",
        "display_name": "Nowy",
        "last_name": "Właściciel",
        "phone": "+48 500 600 700",
        "preferred_language": "en",
    }
    transfer = jacek.post(url, person, JSON).json()
    new = User.objects.get(email="nowy@example.com")
    assert (new.last_name, new.phone, new.preferred_language) == (
        "Właściciel",
        "+48500600700",
        "en",
    )
    assert mail.outbox[-1].subject == "Mieszkownik: Jacek offers you the apartment Na Krzywka"

    # Withdrawn, then offered again and declined: still Jacek's
    cancel = f"/api/ownership-transfers/{transfer['id']}/cancel/"
    assert jacek.post(cancel).json()["status"] == "CANCELLED"
    again = jacek.post(url, to("nowy@example.com"), JSON).json()
    declined = api(new).post(
        f"/api/ownership-transfers/{again['id']}/respond/", {"accept": False}, JSON
    )
    assert declined.json()["status"] == "REJECTED"
    told = Notification.objects.get(recipient=owner, event_type="OWNERSHIP_DECIDED")
    assert "nowy@example.com" in told.title and "Nowy" not in told.title
    apartment.refresh_from_db()
    assert apartment.owner == owner

    LinkRequest.objects.all().delete()  # 10 minutes later: every attempt counts (3 per window)
    third = jacek.post(url, to("nowy@example.com"), JSON).json()
    api(new).post(f"/api/ownership-transfers/{third['id']}/respond/", {"accept": True}, JSON)
    assert jacek.get(f"/api/apartments/{apartment.pk}/").status_code == 404
    assert api(new).get(f"/api/apartments/{apartment.pk}/").json()["is_owner"] is True
    assert Tenancy.objects.filter(user=new).count() == 0  # owner from outside, as Jacek was


def test_offers_are_limited_per_10_minutes_and_per_day(
    apartment: Apartment, owner: User, make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    jacek = api(owner)
    url = f"/api/apartments/{apartment.pk}/transfer/"
    for i in range(3):
        make_user(f"u{i}@example.com")
        made = jacek.post(url, to(f"u{i}@example.com"), JSON).json()
        jacek.post(f"/api/ownership-transfers/{made['id']}/cancel/")
    make_user("u9@example.com")
    limited = jacek.post(url, to("u9@example.com"), JSON)
    assert (limited.status_code, limited.json()["code"]) == (429, "rate_limited")
    assert OwnershipTransfer.objects.count() == 3

    # The daily limit counts the offers made, whatever the 10-minute window says
    LinkRequest.objects.all().delete()
    for i in range(3, 5):
        OwnershipTransfer.objects.create(
            apartment=apartment,
            from_user=owner,
            to_user=make_user(f"u{i}@example.com"),
            status=OwnershipTransfer.Status.CANCELLED,
        )
    daily = jacek.post(url, to("u9@example.com"), JSON)
    assert (daily.status_code, daily.json()["code"]) == (429, "rate_limited")
    assert LinkRequest.objects.count() == 0  # refused before the window counted it


def test_a_withdrawn_offer_cannot_be_accepted(
    apartment: Apartment, house: dict[str, User], api: Callable[[User], Client]
) -> None:
    jacek, kamil = api(house["jacek"]), api(house["kamil"])
    offer = jacek.post(
        f"/api/apartments/{apartment.pk}/transfer/", to("kamil@example.com"), JSON
    ).json()
    assert jacek.post(f"/api/ownership-transfers/{offer['id']}/cancel/").status_code == 200
    late = kamil.post(f"/api/ownership-transfers/{offer['id']}/respond/", {"accept": True}, JSON)
    assert late.status_code == 404
    apartment.refresh_from_db()
    assert apartment.owner == house["jacek"]


def test_the_new_owner_can_end_the_old_owners_stay_and_cut_him_off(
    apartment: Apartment, house: dict[str, User], api: Callable[[User], Client]
) -> None:
    jacek, kamil = api(house["jacek"]), api(house["kamil"])
    offer = jacek.post(
        f"/api/apartments/{apartment.pk}/transfer/", to("kamil@example.com"), JSON
    ).json()
    kamil.post(f"/api/ownership-transfers/{offer['id']}/respond/", {"accept": True}, JSON)
    own = Tenancy.objects.get(apartment=apartment, user=house["kamil"])
    assert own.monthly_rent is None  # no rent to himself
    old = Tenancy.objects.get(apartment=apartment, user=house["jacek"])
    stays = f"/api/apartments/{apartment.pk}/tenancies/{old.pk}"
    archived = kamil.post(f"{stays}/archive/", {"end_date": "2026-11-30"}, JSON)
    assert archived.status_code == 200, archived.json()
    revoked = kamil.post(f"{stays}/revoke-access/", {"revoked": True}, JSON)
    assert (revoked.status_code, revoked.json()["access_revoked"]) == (200, True)
    assert jacek.get(f"/api/apartments/{apartment.pk}/").status_code == 401  # sessions ended
    # The new owner's own stay is still his: no invitation, no cut-off
    mine = f"/api/apartments/{apartment.pk}/tenancies/{own.pk}"
    assert kamil.post(f"{mine}/invite/").json()["code"] == "owner_tenancy"
