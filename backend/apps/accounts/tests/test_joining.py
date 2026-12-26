"""An invitation joins a real account with an apartment only when it is accepted: with public signup
anybody owns an apartment and may type any address (S1, S13 of docs/SECURITY_AUDIT.md)."""

import re
from collections.abc import Callable
from datetime import date, timedelta
from itertools import count
from typing import Any

import pytest
from django.core import mail
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from pytest_django import Settings

from apps.accounts.models import InvitationSent, LinkRequest, MagicLoginToken, User
from apps.accounts.services import (
    INVITATIONS_PER_DAY,
    SIGNUPS_PER_WINDOW,
    UNCONFIRMED_ACCOUNT_TTL,
)
from apps.apartments import services
from apps.apartments.models import Apartment, ApartmentKind, Room, Tenancy
from apps.audit.models import AuditEntry
from apps.cleaning.models import CleaningDutyType, CleaningTaskAssignment
from apps.core.errors import ApiError
from apps.expenses.models import SharedExpense
from apps.utilities.models import TariffVersion, UtilityService

JSON = "application/json"
Post = Callable[..., Any]


@pytest.fixture
def ola(make_user: Callable[..., User]) -> User:
    """A stranger to the owner, with an account of her own."""
    profile = {"last_name": "Lis", "phone": "+48500500500", "last_login": timezone.now()}
    return make_user("ola@example.com", "Aleksandra", "en", **profile)


@pytest.fixture
def base(apartment: Apartment) -> str:
    return f"/api/apartments/{apartment.pk}"


@pytest.fixture
def jacek(owner: User, api: Callable[[User], Client]) -> Client:
    return api(owner)


def person(room: Room, email: str, **fields: object) -> dict[str, object]:
    return {
        "room_id": room.pk,
        "email": email,
        "display_name": "Olka",
        "last_name": "Nowak",
        "phone": "+48600100200",
        "start_date": "2026-01-01",
    } | fields


def click(link_mail: int = -1) -> tuple[Any, Client]:
    token = str(mail.outbox[link_mail].body).split("token=")[1].split()[0]
    client = Client()
    return client.post("/api/auth/verify-token/", {"token": token}, JSON), client


def request_link(email: str) -> None:
    response = Client().post("/api/auth/request-link/", {"email": email}, JSON)
    assert response.status_code == 204


def test_the_owner_learns_nothing_about_an_account_and_the_account_nothing_of_the_owner(
    base: str, rooms: list[Room], jacek: Client, ola: User, api: Callable[[User], Client]
) -> None:
    taken = jacek.post(f"{base}/tenancies/", person(rooms[1], ola.email), JSON)
    free = jacek.post(f"{base}/tenancies/", person(rooms[2], "nobody@example.com"), JSON)
    assert (taken.status_code, free.status_code) == (201, 201)
    own = {"id", "user_id", "room_id", "room_name", "email", "color_hex"}
    first, second = ({k: v for k, v in r.json().items() if k not in own} for r in (taken, free))
    assert first == second  # the same answer whether the address has an account or not
    assert (first["display_name"], first["last_name"], first["phone"]) == (
        "Olka",
        "Nowak",
        "+48600100200",
    )
    assert (first["has_account"], first["invited"]) == (False, True)
    assert taken.json()["email"] == ola.email

    ola.refresh_from_db()
    assert (ola.display_name, ola.last_name, ola.phone) == ("Aleksandra", "Lis", "+48500500500")
    assert not ola.tenancies.exists()
    assert api(ola).get("/api/apartments/").json() == []
    assert api(ola).get(f"{base}/").status_code == 404


def test_nothing_but_the_invitation_is_mailed_before_it_is_accepted(
    base: str, rooms: list[Room], jacek: Client, ola: User
) -> None:
    """A bill with somebody's account number must not reach a person who did not join."""
    jacek.post(f"{base}/tenancies/", person(rooms[1], ola.email), JSON)
    assert [m.to for m in mail.outbox] == [[ola.email]]
    assert "Olka" in str(mail.outbox[0].body)  # the typed name, never the one of the account
    mail.outbox.clear()
    internet = UtilityService.objects.create(
        apartment=rooms[1].apartment, code=UtilityService.Code.INTERNET, name="Internet"
    )
    TariffVersion.objects.create(
        utility_service=internet,
        name="2026",
        valid_from="2026-01-01",
        vat_rate=0,
        split_method="EQUAL",
    )
    period = jacek.post(f"{base}/billing-periods/", {"year": 2026, "month": 1}, JSON).json()["id"]
    entry = {
        "utility_service_id": internet.pk,
        "override_cost_gross": "60.00",
    }
    entered = jacek.post(f"{base}/billing-periods/{period}/entries/", entry, JSON)
    assert entered.status_code == 201, entered.json()
    published = jacek.post(f"{base}/billing-periods/{period}/publish/", {}, JSON)
    assert published.status_code == 200, published.json()
    assert published.json()["shares"][0]["grand_total"] == "60.00"  # but the bill counts her in
    assert mail.outbox == []


def test_accepting_joins_the_account_with_everything_the_person_had(
    apartment: Apartment,
    base: str,
    rooms: list[Room],
    owner: User,
    jacek: Client,
    ola: User,
    make_tenancy: Callable[..., Tenancy],
) -> None:
    Apartment.objects.filter(pk=apartment.pk).update(kind=ApartmentKind.SHARED)
    make_tenancy(owner, rooms[0])
    phone = {"phone": ""}
    User.objects.filter(pk=ola.pk).update(**phone)
    stay = jacek.post(
        f"{base}/tenancies/", person(rooms[1], ola.email, manages=["WASTE"]), JSON
    ).json()
    invited = User.objects.get(pk=stay["user_id"])
    bought = {"paid_by_id": invited.pk, "amount": "20.00", "description": "Sól"}
    expense = jacek.post(f"{base}/expenses/", bought | {"expense_date": "2026-02-01"}, JSON).json()
    kitchen = CleaningDutyType.objects.create(apartment=apartment, name="Kuchnia")
    slot = jacek.post(f"{base}/cleaning-slots/", {"week_start": "2026-07-06"}, JSON).json()["id"]
    duty = {"duty_type_id": kitchen.pk, "user_ids": [invited.pk]}
    assigned = jacek.post(f"{base}/cleaning-slots/{slot}/assignments/", duty, JSON)
    assert assigned.status_code == 201, assigned.json()

    response, client = click(0)

    assert response.status_code == 200, response.json()
    me = response.json()
    assert (me["id"], me["display_name"], me["last_name"]) == (ola.pk, "Aleksandra", "Lis")
    assert [(a["id"], a["manages"]) for a in me["apartments"]] == [(apartment.pk, ["WASTE"])]
    ola.refresh_from_db()
    assert ola.phone == "+48600100200"  # an empty field takes what the owner typed
    assert not User.objects.filter(pk=invited.pk).exists()
    assert SharedExpense.objects.get(pk=expense["id"]).paid_by == ola
    assert set(CleaningTaskAssignment.objects.get().assigned_users.all()) == {ola}
    entry = AuditEntry.objects.get(object_id=expense["id"])
    assert entry.changes["paid_by_id"] == [None, ola.pk]
    seen = {t["id"]: t for t in jacek.get(f"{base}/tenancies/").json()}[stay["id"]]
    assert (seen["last_name"], seen["has_account"], seen["invited"]) == ("Lis", True, False)
    assert client.get(f"{base}/").status_code == 200


def test_the_invited_person_may_own_the_apartment_by_now(
    apartment: Apartment, base: str, rooms: list[Room], jacek: Client, ola: User
) -> None:
    """The offer to take the apartment over came to the same address and was accepted first."""
    rent = {"monthly_rent": "900.00"}
    stay = jacek.post(f"{base}/tenancies/", person(rooms[1], ola.email, **rent), JSON).json()["id"]
    Apartment.objects.filter(pk=apartment.pk).update(owner=ola)
    assert click()[0].status_code == 200
    own = Tenancy.objects.get(pk=stay)
    assert (own.user, own.role, own.monthly_rent) == (ola, "OWNER_RESIDENT", None)


def test_a_second_link_and_a_blocked_account_do_not_join(
    base: str, rooms: list[Room], jacek: Client, ola: User
) -> None:
    stay = jacek.post(f"{base}/tenancies/", person(rooms[1], ola.email), JSON).json()["id"]
    assert jacek.post(f"{base}/tenancies/{stay}/invite/").status_code == 204
    User.objects.filter(pk=ola.pk).update(is_active=False)
    response, _ = click(0)
    assert (response.status_code, response.json()["code"]) == (400, "invalid_token")
    assert Tenancy.objects.get().user.invited_email == ola.email
    User.objects.filter(pk=ola.pk).update(is_active=True)
    assert jacek.post(f"{base}/tenancies/{stay}/invite/").status_code == 204
    assert click(1)[0].status_code == 200
    assert click(2)[0].status_code == 400
    assert Tenancy.objects.get().user == ola


def test_a_link_opens_only_the_address_it_was_mailed_to(
    base: str, rooms: list[Room], jacek: Client, ola: User
) -> None:
    """The owner invites his own mailbox and changes the address to a stranger's in the very moment
    he opens the link (or has it mailed again): the link must not log him in as the stranger."""
    stay = jacek.post(f"{base}/tenancies/", person(rooms[1], "mine@example.com"), JSON).json()["id"]
    invited = User.objects.filter(invited_email="mine@example.com")
    invited.update(invited_email=ola.email)  # the change that lost the race to the link
    response, client = click()
    assert (response.status_code, response.json()["code"]) == (400, "invalid_token")
    assert client.get("/api/auth/me/").status_code == 401

    # The same person has an account by now, and the link went to somebody else before
    assert jacek.post(f"{base}/tenancies/{stay}/invite/").status_code == 204
    link = len(mail.outbox) - 1
    User.objects.filter(invited_email=ola.email).update(
        email="ola.new@example.com", invited_email="", has_account=True
    )
    assert click(link)[0].status_code == 400


def test_a_change_that_waited_for_the_joining_does_not_touch_the_account(
    base: str, rooms: list[Room], jacek: Client, join: Callable[[str], User]
) -> None:
    """The owner's requests read the stay, then wait while the person joins."""
    stay = jacek.post(f"{base}/tenancies/", person(rooms[1], "new@example.com"), JSON).json()["id"]
    before = [Tenancy.objects.select_related("user").get(pk=stay) for _ in range(3)]
    joined = join("new@example.com")
    today = timezone.localdate()
    for changes, code in (({"email": "x@example.com"}, "email_set"), ({"phone": "+48"}, "profile")):
        with pytest.raises(ApiError) as refused:
            services.update_tenancy(before[0], dict(changes), today)
        assert refused.value.code.startswith(code)
    joined.refresh_from_db()
    assert (joined.email, joined.invited_email) == ("new@example.com", "")

    # Merged into another account in the meantime: the stay is that account's now
    other = jacek.post(f"{base}/tenancies/", person(rooms[2], "ola@example.com"), JSON).json()["id"]
    stale = Tenancy.objects.select_related("user").get(pk=other)
    ola = User.objects.create_user("ola@example.com", display_name="Ola")
    join("ola@example.com")
    assert services.archive_tenancy(stale, today, today).user == ola


def test_a_new_person_gets_the_account_with_the_first_click(
    base: str, rooms: list[Room], jacek: Client
) -> None:
    jacek.post(f"{base}/tenancies/", person(rooms[1], "new@example.com"), JSON)
    assert not User.objects.filter(email="new@example.com").exists()
    request_link("new@example.com")
    assert len(mail.outbox) == 1  # the first link still works: nobody else sends it in a loop
    # The link expired: the address typed on the login page brings the invitation again
    MagicLoginToken.objects.update(expires_at=timezone.now())
    assert click()[0].status_code == 400
    request_link("new@example.com")
    assert len(mail.outbox) == 2
    response, _ = click()
    assert response.status_code == 200
    joined = User.objects.get(email="new@example.com")
    assert (joined.has_account, joined.invited_email, joined.last_name) == (True, "", "Nowak")
    request_link("new@example.com")
    assert "your login link" in mail.outbox[-1].subject or "logowania" in mail.outbox[-1].subject


def test_an_invitation_sent_again_has_a_code_for_an_installed_app(
    base: str, rooms: list[Room], jacek: Client
) -> None:
    """The link of an invitation works for a day, its code for 15 minutes (stage 15)."""
    jacek.post(f"{base}/tenancies/", person(rooms[1], "new@example.com"), JSON)
    challenge = "x" * 36

    def ask() -> dict[str, str]:
        MagicLoginToken.objects.update(expires_at=timezone.now())
        body = {"email": "new@example.com", "challenge": challenge}
        assert Client().post("/api/auth/request-link/", body, JSON).status_code == 204
        found = re.search(r"^(\d{4}) (\d{4})$", str(mail.outbox[-1].body), re.MULTILINE)
        assert found, mail.outbox[-1].body
        return {"challenge": challenge, "code": "".join(found.groups())}

    late = ask()
    MagicLoginToken.objects.update(created_at=timezone.now() - timedelta(minutes=16))
    assert Client().post("/api/auth/verify-code/", late, JSON).json()["code"] == "invalid_code"
    joined = Client().post("/api/auth/verify-code/", ask(), JSON)
    assert joined.status_code == 200, joined.json()
    assert [a["name"] for a in joined.json()["apartments"]] == [Apartment.objects.get().name]


def test_an_account_logs_in_without_joining(
    base: str, rooms: list[Room], jacek: Client, ola: User
) -> None:
    jacek.post(f"{base}/tenancies/", person(rooms[1], ola.email), JSON)
    request_link(ola.email)
    response, _ = click()
    assert response.json()["apartments"] == []
    assert Tenancy.objects.get().user.invited_email == ola.email  # the invitation still waits


@pytest.mark.parametrize("public_signup", [False, True])
def test_a_removed_person_can_no_longer_join(
    base: str, rooms: list[Room], jacek: Client, ola: User, settings: Settings, public_signup: bool
) -> None:
    settings.ALLOW_PUBLIC_SIGNUP = public_signup
    stay = jacek.post(f"{base}/tenancies/", person(rooms[1], ola.email), JSON).json()["id"]
    removed = jacek.post(f"{base}/tenancies/{stay}/remove/", {}, JSON)
    assert removed.status_code == 200, removed.json()
    response, _ = click()
    assert (response.status_code, response.json()["code"]) == (403, "access_revoked")
    request_link(ola.email)
    assert click()[0].status_code == 200  # her own account is not touched by it


def test_an_ended_stay_brings_no_new_invitation(
    base: str, rooms: list[Room], jacek: Client
) -> None:
    """The owner cannot send one either (``tenancy_archived``)."""
    stay = jacek.post(f"{base}/tenancies/", person(rooms[1], "ola@example.com"), JSON).json()["id"]
    ended = jacek.post(f"{base}/tenancies/{stay}/archive/", {"end_date": "2026-02-01"}, JSON)
    assert ended.status_code == 200, ended.json()
    MagicLoginToken.objects.all().delete()
    mail.outbox.clear()
    request_link("ola@example.com")
    assert mail.outbox == []


def test_an_account_nobody_used_takes_the_name_from_the_invitation(
    base: str, rooms: list[Room], jacek: Client, settings: Settings
) -> None:
    """Somebody else may have signed the address up, with a name for a joke."""
    settings.ALLOW_PUBLIC_SIGNUP = True
    body = {"email": "ola@example.com", "display_name": "Głupia nazwa", "preferred_language": "en"}
    assert Client().post("/api/auth/signup/", body, JSON).status_code == 204
    jacek.post(f"{base}/tenancies/", person(rooms[1], "ola@example.com"), JSON)
    me = click()[0].json()
    assert (me["display_name"], me["preferred_language"]) == ("Olka", "pl")


def test_the_address_and_the_data_are_corrected_until_the_person_joins(
    base: str, rooms: list[Room], jacek: Client, owner: User
) -> None:
    stay = jacek.post(f"{base}/tenancies/", person(rooms[1], "ola@exmaple.com"), JSON).json()["id"]
    url = f"{base}/tenancies/{stay}/"
    changes = {"email": "ola@example.com", "last_name": "Lis", "display_name": "Ola"}
    fixed = jacek.patch(url, changes, JSON).json()
    assert (fixed["email"], fixed["last_name"], fixed["display_name"]) == (
        "ola@example.com",
        "Lis",
        "Ola",
    )
    assert [m.to for m in mail.outbox] == [["ola@exmaple.com"], ["ola@example.com"]]
    assert click(0)[0].status_code == 400  # the link sent to the wrong address is dead
    assert click(1)[0].status_code == 200
    again = jacek.patch(url, {"email": "x@example.com"}, JSON)
    assert (again.status_code, again.json()["code"]) == (409, "email_set")

    other = jacek.post(f"{base}/tenancies/", person(rooms[2], "x@example.com"), JSON).json()["id"]
    for used in (owner.email, "ola@example.com"):  # people of this very apartment
        taken = jacek.patch(f"{base}/tenancies/{other}/", {"email": used}, JSON)
        assert (taken.status_code, taken.json()["code"]) == (409, "email_taken")


def test_a_person_the_owner_knows_already_is_added_at_once(
    base: str,
    rooms: list[Room],
    owner: User,
    jacek: Client,
    ola: User,
    make_tenancy: Callable[..., Tenancy],
) -> None:
    make_tenancy(ola, rooms[1], end=date(2026, 6, 30), status="ARCHIVED")
    back = jacek.post(
        f"{base}/tenancies/", person(rooms[2], ola.email, start_date="2026-09-01"), JSON
    ).json()
    assert (back["user_id"], back["has_account"], back["last_name"]) == (ola.pk, True, "Lis")
    twice = jacek.post(f"{base}/tenancies/", person(rooms[0], ola.email), JSON)
    assert twice.json()["code"] == "user_already_resident"


def test_invitations_have_a_daily_limit(base: str, rooms: list[Room], jacek: Client) -> None:
    """Our mail server is not for writing to strangers."""
    for i in range(INVITATIONS_PER_DAY):
        added = jacek.post(f"{base}/tenancies/", person(rooms[1], f"p{i}@example.com"), JSON)
        assert added.status_code == 201
    refused = jacek.post(f"{base}/tenancies/", person(rooms[1], "last@example.com"), JSON)
    assert (refused.status_code, refused.json()["code"]) == (429, "invite_limit")
    assert not Tenancy.objects.filter(user__invited_email="last@example.com").exists()
    quiet = person(rooms[1], "last@example.com", send_invite=False)
    stay = jacek.post(f"{base}/tenancies/", quiet, JSON).json()["id"]
    assert jacek.post(f"{base}/tenancies/{stay}/invite/").json()["code"] == "invite_limit"
    assert len(mail.outbox) == INVITATIONS_PER_DAY

    InvitationSent.objects.update(created_at=timezone.now() - timedelta(days=1, minutes=1))
    assert jacek.post(f"{base}/tenancies/{stay}/invite/").status_code == 204
    call_command("prune_auth")
    assert InvitationSent.objects.count() == 1


def test_an_account_nobody_confirmed_does_not_stay(
    settings: Settings, make_user: Callable[..., User], owner: User
) -> None:
    """Public signup makes the account before the mail is opened: the address may be a stranger's,
    with a name somebody else has chosen."""
    settings.ALLOW_PUBLIC_SIGNUP = True

    def sign_up(name: str) -> None:
        body = {"email": "ola@example.com", "display_name": name, "preferred_language": "pl"}
        assert Client().post("/api/auth/signup/", body, JSON).status_code == 204

    sign_up("Głupia nazwa")
    sign_up("Ola")
    account = User.objects.get(email="ola@example.com")
    assert account.display_name == "Ola"
    call_command("prune_auth")
    assert User.objects.filter(pk=account.pk).exists()  # it may still be confirmed
    long_ago = timezone.now() - UNCONFIRMED_ACCOUNT_TTL - timedelta(days=1)
    User.objects.update(created_at=long_ago)
    assert click()[0].status_code == 200
    sign_up("Ktoś inny")
    account.refresh_from_db()
    assert account.display_name == "Ola"  # confirmed: only she changes it now
    unused = make_user("unused@example.com")
    User.objects.update(created_at=long_ago)
    call_command("prune_auth")
    assert set(User.objects.all()) == {owner, account}
    assert not User.objects.filter(pk=unused.pk).exists()


def test_the_server_takes_only_so_many_sign_ups_at_a_time(
    settings: Settings, make_user: Callable[..., User]
) -> None:
    """Many addresses, also made-up ones, do not get around it. An address with an account uses
    it up like a new one, so it does not tell them apart; logging in still works."""
    settings.ALLOW_PUBLIC_SIGNUP = True
    ola = make_user("ola@example.com", last_login=timezone.now())
    known = [
        make_user(f"known{i}@example.com", last_login=timezone.now()).email
        for i in range(SIGNUPS_PER_WINDOW // 2)
    ]
    new = [f"bot{i}@example.com" for i in range(SIGNUPS_PER_WINDOW - len(known))]
    addresses = (f"203.0.113.{i}" for i in count(1))

    def sign_up(email: str) -> int:
        body = {"email": email, "display_name": "X", "preferred_language": "pl"}
        visitor = Client(REMOTE_ADDR=next(addresses))
        return int(visitor.post("/api/auth/signup/", body, JSON).status_code)

    assert {sign_up(email) for email in known + new} == {204}
    assert (sign_up("new@example.com"), sign_up(ola.email)) == (429, 429)
    assert not User.objects.filter(email="new@example.com").exists()
    request_link(ola.email)
    assert click()[0].status_code == 200
    LinkRequest.objects.update(created_at=timezone.now() - timedelta(minutes=11))
    assert sign_up("new@example.com") == 204


def test_an_account_made_by_an_offer_goes_after_the_offer(
    apartment: Apartment, jacek: Client, offer: Callable[..., Any]
) -> None:
    body = {"email": "ola@example.com", "display_name": "X", "phone": "+48600100200"}
    made = offer(jacek, apartment.pk, body).json()["id"]
    User.objects.filter(email="ola@example.com").update(
        created_at=timezone.now() - UNCONFIRMED_ACCOUNT_TTL - timedelta(days=1)
    )
    call_command("prune_auth")
    assert User.objects.filter(email="ola@example.com").exists()  # the offer still waits
    assert jacek.post(f"/api/ownership-transfers/{made}/cancel/").status_code == 200
    request_link("ola@example.com")
    call_command("prune_auth")
    assert User.objects.filter(email="ola@example.com").exists()  # a link to log in still works
    MagicLoginToken.objects.update(expires_at=timezone.now())
    call_command("prune_auth")
    assert not User.objects.filter(email="ola@example.com").exists()
