"""Handing an apartment over to another owner (K5 of stage 7)."""

import re
from collections.abc import Callable
from typing import Any

import pytest
from django.core import mail
from django.test import Client

from apps.accounts.models import LinkRequest, User
from apps.apartments.models import Apartment, OwnershipTransfer, Room, Tenancy
from apps.notifications.models import Notification, NotificationSettings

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
    apartment: Apartment,
    house: dict[str, User],
    api: Callable[[User], Client],
    offer: Callable[..., Any],
) -> None:
    jacek, kamil = api(house["jacek"]), api(house["kamil"])
    assert offer(kamil, apartment.pk, to("ola@example.com")).status_code == 403
    made = offer(jacek, apartment.pk, to("kamil@example.com"))
    assert made.status_code == 201, made.json()
    transfer = made.json()
    # The typed address, not the name of the account, until that person accepts
    assert (transfer["to_name"], transfer["status"]) == ("kamil@example.com", "PENDING")
    assert offer(jacek, apartment.pk, to("ola@example.com")).json()["code"] == "transfer_pending"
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
    offer: Callable[..., Any],
) -> None:
    jacek = api(owner)  # manages from outside: no stay of his own
    make_tenancy(make_user("kamil@example.com", "Kamil"), rooms[1])
    url = f"/api/apartments/{apartment.pk}/transfer/"
    assert offer(jacek, apartment.pk, to(owner.email)).json()["code"] == "transfer_to_self"
    # Without a name always refused: the answer must not tell whether the address has an account
    for email in ("nowy@example.com", "kamil@example.com"):
        assert jacek.post(url, {"email": email, "code": "12345678"}, JSON).status_code == 422
    person = {
        "email": "nowy@example.com",
        "display_name": "Nowy",
        "last_name": "Właściciel",
        "phone": "+48 500 600 700",
        "preferred_language": "en",
    }
    transfer = offer(jacek, apartment.pk, person).json()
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
    again = offer(jacek, apartment.pk, to("nowy@example.com")).json()
    declined = api(new).post(
        f"/api/ownership-transfers/{again['id']}/respond/", {"accept": False}, JSON
    )
    assert declined.json()["status"] == "REJECTED"
    told = Notification.objects.get(recipient=owner, event_type="OWNERSHIP_DECIDED")
    assert "nowy@example.com" in told.title and "Nowy" not in told.title
    apartment.refresh_from_db()
    assert apartment.owner == owner

    LinkRequest.objects.all().delete()  # 10 minutes later: every attempt counts (3 per window)
    third = offer(jacek, apartment.pk, to("nowy@example.com")).json()
    api(new).post(f"/api/ownership-transfers/{third['id']}/respond/", {"accept": True}, JSON)
    assert jacek.get(f"/api/apartments/{apartment.pk}/").status_code == 404
    assert api(new).get(f"/api/apartments/{apartment.pk}/").json()["is_owner"] is True
    assert Tenancy.objects.filter(user=new).count() == 0  # owner from outside, as Jacek was


def test_the_old_owner_gets_the_mail_whatever_his_settings_say(
    apartment: Apartment,
    house: dict[str, User],
    api: Callable[[User], Client],
    offer: Callable[..., Any],
) -> None:
    """Somebody else at his computer could switch the mails off, then hand the apartment over."""
    NotificationSettings.objects.create(user=house["jacek"], email_categories=[])
    jacek, kamil = api(house["jacek"]), api(house["kamil"])
    for accept in (False, True):
        made = offer(jacek, apartment.pk, to("kamil@example.com")).json()
        mail.outbox.clear()
        respond = f"/api/ownership-transfers/{made['id']}/respond/"
        assert kamil.post(respond, {"accept": accept}, JSON).status_code == 200
        mails = [m.subject for m in mail.outbox if m.to == [house["jacek"].email]]
        assert mails == ["Mieszkownik: Kamil przejmuje mieszkanie Na Krzywka"] * accept


def mailed_code() -> str:
    match = re.search(r"^(\d{4}) (\d{4})$", str(mail.outbox[-1].body), re.MULTILINE)
    assert match, mail.outbox[-1].body
    return "".join(match.groups())


def test_an_offer_needs_the_code_from_the_owners_mail(
    apartment: Apartment, house: dict[str, User], api: Callable[[User], Client]
) -> None:
    """Whoever sits down at his computer cannot give the apartment to himself."""
    jacek = api(house["jacek"])
    base = f"/api/apartments/{apartment.pk}"

    def send(email: str, code: str, where: str = base) -> tuple[int, str]:
        answer = jacek.post(f"{where}/transfer/", to(email) | {"code": code}, JSON)
        return answer.status_code, answer.json().get("code", "")

    wrong = (400, "invalid_code")
    assert jacek.post(f"{base}/transfer/", to("kamil@example.com"), JSON).status_code == 422
    assert send("kamil@example.com", "12345678") == wrong
    ask = {"email": "kamil@example.com"}
    assert jacek.post(f"{base}/transfer-code/", ask, JSON).status_code == 204
    assert [m.to for m in mail.outbox] == [["jacek@example.com"]]
    assert "Nowy właściciel: kamil@example.com" in str(mail.outbox[0].body)
    code = mailed_code()

    # For this person and apartment only
    assert send("ola@example.com", code) == wrong
    second = Apartment.objects.create(owner=house["jacek"], name="Drugie")
    assert send("kamil@example.com", code, f"/api/apartments/{second.pk}") == wrong
    # Nor do the codes of the payment details work here, and the other way round
    details = {"blik_phone": "+48500100200"}
    assert jacek.post(f"{base}/payment-code/", details, JSON).status_code == 204
    assert send("kamil@example.com", mailed_code()) == wrong
    assert jacek.patch(f"{base}/", details | {"payment_code": code}, JSON).status_code == 400
    assert not OwnershipTransfer.objects.exists()
    assert not Notification.objects.exists()

    assert send("kamil@example.com", code) == (201, "")
    assert OwnershipTransfer.objects.get().to_user == house["kamil"]


def test_five_wrong_codes_and_the_offer_needs_a_new_mail(
    apartment: Apartment, house: dict[str, User], api: Callable[[User], Client]
) -> None:
    jacek = api(house["jacek"])
    base = f"/api/apartments/{apartment.pk}"
    jacek.post(f"{base}/transfer-code/", {"email": "kamil@example.com"}, JSON)
    code = mailed_code()
    other = f"{(int(code) + 1) % 10**8:08}"
    for guess in [other] * 5 + [code]:
        body = to("kamil@example.com") | {"code": guess}
        assert jacek.post(f"{base}/transfer/", body, JSON).json()["code"] == "invalid_code"
    assert not OwnershipTransfer.objects.exists()


def test_offers_are_limited_per_10_minutes_and_per_day(
    apartment: Apartment,
    owner: User,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
    offer: Callable[..., Any],
) -> None:
    jacek = api(owner)
    for i in range(3):
        make_user(f"u{i}@example.com")
        made = offer(jacek, apartment.pk, to(f"u{i}@example.com")).json()
        jacek.post(f"/api/ownership-transfers/{made['id']}/cancel/")
    make_user("u9@example.com")
    limited = offer(jacek, apartment.pk, to("u9@example.com"))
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
    daily = offer(jacek, apartment.pk, to("u9@example.com"))
    assert (daily.status_code, daily.json()["code"]) == (429, "rate_limited")
    assert LinkRequest.objects.count() == 0  # refused before the window counted it


def test_a_withdrawn_offer_cannot_be_accepted(
    apartment: Apartment,
    house: dict[str, User],
    api: Callable[[User], Client],
    offer: Callable[..., Any],
) -> None:
    jacek, kamil = api(house["jacek"]), api(house["kamil"])
    made = offer(jacek, apartment.pk, to("kamil@example.com")).json()
    assert jacek.post(f"/api/ownership-transfers/{made['id']}/cancel/").status_code == 200
    late = kamil.post(f"/api/ownership-transfers/{made['id']}/respond/", {"accept": True}, JSON)
    assert late.status_code == 404
    apartment.refresh_from_db()
    assert apartment.owner == house["jacek"]


def test_the_new_owner_can_end_the_old_owners_stay_and_cut_him_off(
    apartment: Apartment,
    house: dict[str, User],
    api: Callable[[User], Client],
    offer: Callable[..., Any],
) -> None:
    jacek, kamil = api(house["jacek"]), api(house["kamil"])
    made = offer(jacek, apartment.pk, to("kamil@example.com")).json()
    kamil.post(f"/api/ownership-transfers/{made['id']}/respond/", {"accept": True}, JSON)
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
