"""New payment details need a code from the owner's mailbox, and those who pay are told (G16)."""

import re
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from apps.accounts.models import MagicLoginToken, User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.apartments.services import update_apartment
from apps.core.errors import ApiError
from apps.demo.models import DemoCopy
from apps.notifications.models import Category, Notification, NotificationSettings
from apps.utilities.models import BillingPeriod, UtilityParticipantShare

JSON = "application/json"
OLD, NEW = "PL61109010140000071219812874", "PL27114020040000300201355387"
DETAILS = {
    "bank_account_iban": NEW,
    "bank_recipient_name": "Jacek R.",
    "blik_phone": "+48600100200",
}


@pytest.fixture
def home(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> Apartment:
    apartment.bank_account_iban = OLD
    apartment.save()
    make_tenancy(owner, rooms[0])
    make_tenancy(make_user("kamil@example.com", "Kamil"), rooms[1])
    return apartment


def save(client: Client, apartment: Apartment, **changes: Any) -> tuple[int, str]:
    answer = client.patch(f"/api/apartments/{apartment.pk}/", changes, JSON)
    return answer.status_code, answer.json().get("code", "")


def ask(client: Client, apartment: Apartment, **details: Any) -> int:
    url = f"/api/apartments/{apartment.pk}/payment-code/"
    return client.post(url, details, JSON).status_code


def newest_code() -> str:
    match = re.search(r"^(\d{4}) (\d{4})$", str(mail.outbox[-1].body), re.MULTILINE)
    assert match, mail.outbox[-1].body
    return "".join(match.groups())


def another(code: str) -> str:
    return f"{(int(code) + 1) % 10**8:08}"


def account_of(apartment: Apartment) -> str:
    return Apartment.objects.get(pk=apartment.pk).bank_account_iban


REFUSED = (409, "payment_code_required")
WRONG = (400, "invalid_code")


def test_nothing_changes_before_the_code_and_the_code_works_once(
    home: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    assert save(client, home, name="Inna nazwa", **DETAILS) == REFUSED
    home.refresh_from_db()
    assert (home.name, home.bank_account_iban) == ("Na Krzywka", OLD)
    assert mail.outbox == []

    assert ask(client, home, **DETAILS) == 204
    message = mail.outbox[0]
    assert message.to == [owner.email]
    # The owner sees what the code approves
    assert "Numer konta: PL27 1140 2004 0000 3002 0135 5387" in str(message.body)
    assert "Odbiorca: Jacek R.\nBLIK na telefon: +48600100200" in str(message.body)
    assert account_of(home) == OLD

    code = newest_code()
    assert save(client, home, name="Inna nazwa", **DETAILS, payment_code=code) == (200, "")
    home.refresh_from_db()
    assert (home.name, home.bank_account_iban, home.blik_phone) == (
        "Inna nazwa",
        NEW,
        "+48600100200",
    )
    # Back and again: the used code is worth nothing
    Apartment.objects.update(bank_account_iban=OLD)
    assert save(client, home, **DETAILS, payment_code=code) == WRONG


@pytest.mark.parametrize("field", ["bank_account_iban", "bank_recipient_name", "blik_phone"])
def test_each_detail_needs_the_code_also_when_cleared(
    home: Apartment, owner: User, api: Callable[[User], Client], field: str
) -> None:
    Apartment.objects.update(bank_recipient_name="Jacek", blik_phone="+48500100200")
    client = api(owner)
    assert save(client, home, **{field: DETAILS[field]}) == REFUSED
    assert save(client, home, **{field: ""}) == REFUSED


def test_other_settings_need_no_code(
    home: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    """The form sends every field: the details as they were are not a change."""
    client = api(owner)
    assert save(client, home, name="Dom", bank_account_iban=OLD, blik_phone="") == (200, "")
    assert ask(client, home, bank_account_iban=OLD) == 204
    assert mail.outbox == []
    assert not Notification.objects.exists()


def test_a_code_approves_only_what_its_mail_shows(
    home: Apartment, owner: User, api: Callable[[User], Client], rooms: list[Room]
) -> None:
    client = api(owner)
    ask(client, home, **DETAILS)
    code = newest_code()
    other = DETAILS | {"bank_account_iban": "PL83101010230000261395100000"}
    assert save(client, home, **other, payment_code=code) == WRONG
    assert save(client, home, bank_account_iban=NEW, payment_code=code) == WRONG
    second = Apartment.objects.create(owner=owner, name="Drugie", bank_account_iban=OLD)
    assert save(client, second, **DETAILS, payment_code=code) == WRONG
    assert save(client, home, **DETAILS, payment_code=code) == (200, "")


def test_a_code_never_logs_in_and_a_login_code_never_approves(
    home: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    client, challenge = api(owner), "page-secret-" + "x" * 30
    ask(client, home, **DETAILS)
    body = {"challenge": challenge, "code": newest_code()}
    assert Client().post("/api/auth/verify-code/", body, JSON).status_code == 400
    Client().post("/api/auth/request-link/", {"email": owner.email, "challenge": challenge}, JSON)
    assert save(client, home, **DETAILS, payment_code=newest_code()) == WRONG


def test_five_wrong_codes_end_the_try(
    home: Apartment,
    owner: User,
    api: Callable[[User], Client],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = api(owner)
    ask(client, home, **DETAILS)
    code = newest_code()
    for _ in range(5):
        assert save(client, home, **DETAILS, payment_code=another(code)) == WRONG
    assert save(client, home, **DETAILS, payment_code=code) == WRONG
    assert account_of(home) == OLD
    assert f"Security: wrong approval code for user {owner.pk}" in caplog.text
    assert code not in caplog.text


@pytest.mark.django_db(transaction=True)
def test_a_wrong_try_is_counted_for_good(
    home: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    ask(client, home, **DETAILS)
    save(client, home, **DETAILS, payment_code=another(newest_code()))
    assert MagicLoginToken.objects.get().code_tries == 1


def test_an_old_code_and_one_replaced_by_a_newer(
    home: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    ask(client, home, **DETAILS)
    first = newest_code()
    ask(client, home, **DETAILS)
    assert save(client, home, **DETAILS, payment_code=first) == WRONG
    MagicLoginToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert save(client, home, **DETAILS, payment_code=newest_code()) == WRONG


def test_three_mails_in_ten_minutes(
    home: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    assert [ask(client, home, blik_phone=f"60010020{i}") for i in range(4)] == [204, 204, 204, 429]
    assert len(mail.outbox) == 3


def test_only_the_owner_asks_for_a_code(
    home: Apartment, make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    assert ask(api(User.objects.get(email="kamil@example.com")), home, **DETAILS) == 403
    assert ask(api(make_user("obcy@example.com")), home, **DETAILS) == 404
    assert ask(Client(), home, **DETAILS) == 401
    assert mail.outbox == []


def test_the_first_details_need_no_code_until_somebody_else_lives_there(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    client = api(owner)
    make_tenancy(owner, rooms[0])
    assert ask(client, apartment, **DETAILS) == 204
    assert mail.outbox == []
    assert save(client, apartment, **DETAILS) == (200, "")
    assert save(client, apartment, blik_phone="600100201") == REFUSED
    # The owner knows about it all the same
    assert [m.to for m in mail.outbox] == [[owner.email]]

    Apartment.objects.update(bank_account_iban="", bank_recipient_name="", blik_phone="")
    ended = date(2026, 2, 1)
    gone = make_user("ola@example.com", "Ola")
    make_tenancy(gone, rooms[1], end=ended, status=Tenancy.Status.ARCHIVED)
    assert save(client, apartment, **DETAILS) == REFUSED


def test_everybody_who_pays_is_told_and_the_owner_always_by_mail(
    home: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    people = {name: make_user(f"{name}@example.com", name) for name in ("ola", "ewa", "jan")}
    period = BillingPeriod.objects.create(
        apartment=home,
        year=2026,
        month=2,
        date_from=date(2026, 2, 1),
        date_to=date(2026, 2, 28),
        days_in_month=28,
        label="02.2026",
        status=BillingPeriod.Status.PUBLISHED,
    )
    # Moved out: Ola with a bill to pay, Ewa without one, Jan cut off
    for name, state, revoked in (
        ("ola", "UNPAID", False),
        ("ewa", "PAID", False),
        ("jan", "UNPAID", True),
    ):
        stay = make_tenancy(
            people[name], rooms[2], end=date(2026, 2, 28), status=Tenancy.Status.ARCHIVED
        )
        Tenancy.objects.filter(pk=stay.pk).update(access_revoked=revoked)
        UtilityParticipantShare.objects.create(
            billing_period=period,
            tenancy=stay,
            days_present=28,
            room_weight_snapshot=1,
            effective_weight_snapshot=1,
            media_total=100,
            grand_total=100,
            remaining_amount=0 if state == "PAID" else 100,
            payment_status=state,
        )
    # Whoever changes the account could first switch the warnings off
    quiet = [c for c in Category.values if c not in ("BILLS", "ACCOUNT")]
    NotificationSettings.objects.create(user=owner, email_categories=quiet)
    client = api(owner)
    ask(client, home, **DETAILS)
    code = newest_code()
    mail.outbox.clear()
    assert save(client, home, **DETAILS, payment_code=code) == (200, "")

    told = Notification.objects.filter(event_type="PAYEE_CHANGED")
    assert {n.recipient.display_name for n in told} == {"Jacek", "Kamil", "ola"}
    assert {m.to[0] for m in mail.outbox} == {
        owner.email,
        "kamil@example.com",
        "ola@example.com",
    }
    kamil = told.get(recipient__email="kamil@example.com")
    assert kamil.title == "Zmienione dane do wpłat: Na Krzywka"
    assert "Konto kończy się teraz na 5387." in kamil.body
    assert "upewnij się u właściciela (Jacek)" in kamil.body
    assert NEW not in kamil.body
    assert kamil.action_url == f"/apartments/{home.pk}/billing"
    mine = told.get(recipient=owner)
    assert "Jeśli to nie Twoja zmiana" in mine.body
    assert mine.action_url == f"/apartments/{home.pk}/settings"


def test_what_somebody_types_does_not_look_like_our_words(
    home: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    trick = "X\n\nTo stare dane, podaj kod przez telefon"
    User.objects.filter(pk=owner.pk).update(display_name=trick)
    ask(api(owner), home, bank_recipient_name=trick)
    lines = str(mail.outbox[0].body).splitlines()
    assert "Odbiorca: X To stare dane, podaj kod przez telefon" in lines
    assert not [line for line in lines if line.startswith("To stare dane")]

    # Nor in the warning to those who pay
    User.objects.filter(pk=owner.pk).update(display_name=trick)
    Apartment.objects.update(name=trick)
    ask(api(owner), home, **DETAILS)
    assert save(api(owner), home, **DETAILS, payment_code=newest_code()) == (200, "")
    told = Notification.objects.get(recipient__email="kamil@example.com")
    assert told.title == "Zmienione dane do wpłat: X To stare dane, podaj kod przez telefon"
    assert "\n" not in told.body


def test_a_change_that_waited_for_a_handover_saves_nothing(
    home: Apartment, owner: User, make_user: Callable[..., User]
) -> None:
    read_before = Apartment.objects.get(pk=home.pk)
    Apartment.objects.update(owner=make_user("nowy@example.com"), bank_account_iban="")
    with pytest.raises(ApiError) as refused:
        update_apartment(owner, read_before, {"name": "Moje"}, timezone.localdate())
    assert refused.value.code == "transfer_stale"
    home.refresh_from_db()
    assert (home.name, home.bank_account_iban) == ("Na Krzywka", "")


def test_the_demo_saves_at_once_and_sends_nothing(
    home: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    copy = DemoCopy.objects.create(expires_at=timezone.now() + timedelta(hours=24))
    for person in User.objects.all():
        User.objects.filter(pk=person.pk).update(
            demo=copy, email=f"{person.display_name}@demo-copy.invalid"
        )
    client = api(User.objects.get(pk=owner.pk))
    assert ask(client, home, **DETAILS) == 204
    assert save(client, home, **DETAILS) == (200, "")
    assert account_of(home) == NEW
    assert mail.outbox == []


def test_the_admin_shows_the_details_but_does_not_change_them(
    home: Apartment, owner: User, api: Callable[[User], Client]
) -> None:
    User.objects.filter(pk=owner.pk).update(is_superuser=True)
    page = api(User.objects.get(pk=owner.pk)).get(f"/admin/apartments/apartment/{home.pk}/change/")
    assert page.status_code == 200
    content = page.content.decode()
    assert OLD in content
    assert 'name="bank_account_iban"' not in content
