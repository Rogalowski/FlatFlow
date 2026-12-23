"""Deleting an account (K6, K8 of stage 7): obstacles, the mailed link, anonymization."""

import re
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from apps.accounts.models import MagicLoginToken, User
from apps.apartments.models import Apartment, OwnershipTransfer, Room, Tenancy
from apps.audit.models import AuditEntry
from apps.expenses.models import SharedExpense
from apps.notifications.models import Notification, NotificationSettings
from apps.utilities.models import BillingPeriod, UtilityParticipantShare

JSON = "application/json"


def token_of(message: mail.EmailMessage) -> str:
    match = re.search(r"/auth/delete\?token=([\w-]+)", str(message.body))
    assert match, message.body
    return match.group(1)


@pytest.fixture
def kamil(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> User:
    """A former tenant with history: a purchase and the log of it."""
    person = make_user("kamil@example.com", "Kamil", last_name="Lis", phone="+48600100200")
    make_tenancy(owner, rooms[0])
    stay = make_tenancy(person, rooms[1], end=date(2026, 6, 30), status=Tenancy.Status.ARCHIVED)
    expense = SharedExpense.objects.create(
        apartment=apartment,
        paid_by=person,
        created_by=person,
        expense_date=date(2026, 3, 1),
        billing_year=2026,
        amount=Decimal("12.00"),
        description="Mleko",
    )
    AuditEntry.objects.create(
        apartment=apartment,
        actor=person,
        module="EXPENSES",
        action="CREATED",
        object_type="expenses.sharedexpense",
        object_id=expense.pk,
        object_label="Mleko",
        changes={"paid_by_id": [None, person.pk]},
    )
    assert stay.pk
    return person


def test_a_former_tenant_deletes_the_account_and_history_stays(
    apartment: Apartment,
    owner: User,
    kamil: User,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    client = api(kamil)
    assert client.get("/api/auth/me/deletion/").json() == {"blockers": []}
    NotificationSettings.objects.create(user=kamil, telegram_chat_id="5")
    Notification.objects.create(recipient=kamil, event_type="ACTIVITY", title="x", body="x")
    assert client.post("/api/auth/me/delete-request/").status_code == 204
    token = token_of(mail.outbox[-1])
    assert mail.outbox[-1].subject == "Mieszkownik: potwierdź usunięcie konta"

    # The deletion link never logs in; a login link never deletes
    assert Client().post("/api/auth/verify-token/", {"token": token}, JSON).status_code == 400
    response = client.post("/api/auth/delete-account/", {"token": token}, JSON)
    assert response.status_code == 204
    kamil.refresh_from_db()
    assert (kamil.display_name, kamil.last_name, kamil.phone) == ("Kamil", "", "")
    assert kamil.email == f"removed-{kamil.pk}@removed.invalid"
    assert (kamil.is_active, kamil.is_staff, kamil.is_superuser) == (False, False, False)
    assert kamil.removed_at is not None
    assert not Notification.objects.filter(recipient=kamil).exists()
    assert not NotificationSettings.objects.filter(user=kamil).exists()
    assert not MagicLoginToken.objects.filter(user=kamil).exists()
    assert client.get("/api/auth/me/").status_code == 401  # logged out

    # History stays, named in the reader's language
    jacek = api(owner)
    expenses = jacek.get(f"/api/apartments/{apartment.pk}/expenses/?year=2026").json()
    assert expenses[0]["paid_by_name"] == "Kamil (usunięty użytkownik)"
    owner.preferred_language = "en"
    owner.save()
    log = api(owner).get(f"/api/apartments/{apartment.pk}/audit/").json()["results"]
    assert (log[0]["actor_name"], log[0]["people"]) == (
        "Kamil (deleted user)",
        {str(kamil.pk): "Kamil (deleted user)"},
    )
    stays = api(owner).get(f"/api/apartments/{apartment.pk}/tenancies/").json()
    assert "Kamil (deleted user)" in [s["display_name"] for s in stays]

    # No login any more; the old address may start a new, separate account
    sent = len(mail.outbox)
    Client().post("/api/auth/request-link/", {"email": "kamil@example.com"}, JSON)
    assert len(mail.outbox) == sent
    assert User.objects.filter(email="kamil@example.com").count() == 0
    fresh = make_user("kamil@example.com", "Kamil")
    assert fresh.pk != kamil.pk


def test_obstacles_come_first(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    ola = make_user("ola@example.com", "Ola")
    make_tenancy(ola, rooms[1])
    response = api(ola).post("/api/auth/me/delete-request/")
    assert (response.status_code, response.json()["code"]) == (409, "account_has_tenancy")
    assert api(ola).get("/api/auth/me/deletion/").json()["blockers"] == [
        {"code": "account_has_tenancy", "apartments": ["Na Krzywka"]}
    ]

    owner.is_superuser = True
    owner.save()
    codes = [b["code"] for b in api(owner).get("/api/auth/me/deletion/").json()["blockers"]]
    assert codes == ["account_owns_apartments", "last_superuser"]
    assert mail.outbox == []


def test_an_owner_of_an_empty_apartment_takes_it_along_and_pending_offers_end(
    apartment: Apartment,
    owner: User,
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    solo = make_user("solo@example.com", "Solo")
    empty = Apartment.objects.create(owner=solo, name="Puste")
    Room.objects.create(apartment=empty, name="P1", cost_weight=Decimal("1"))
    offer = OwnershipTransfer.objects.create(apartment=apartment, from_user=owner, to_user=solo)
    client = api(solo)
    client.post("/api/auth/me/delete-request/")
    token = token_of(mail.outbox[-1])
    assert client.post("/api/auth/delete-account/", {"token": token}, JSON).status_code == 204
    assert not Apartment.objects.filter(name="Puste").exists()
    offer.refresh_from_db()
    assert offer.status == "CANCELLED"


def test_a_foreign_expired_or_used_token_is_refused(
    kamil: User, make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    other = make_user("other@example.com", "Other")
    api(other).post("/api/auth/me/delete-request/")
    foreign = token_of(mail.outbox[-1])
    client = api(kamil)
    refused = client.post("/api/auth/delete-account/", {"token": foreign}, JSON)
    assert (refused.status_code, refused.json()["code"]) == (400, "invalid_token")
    other.refresh_from_db()
    assert other.is_active

    client.post("/api/auth/me/delete-request/")
    token = token_of(mail.outbox[-1])
    MagicLoginToken.objects.filter(user=kamil).update(
        expires_at=timezone.now() - timedelta(minutes=1)
    )
    assert client.post("/api/auth/delete-account/", {"token": token}, JSON).status_code == 400
    # A login link of the same user is no deletion link
    Client().post("/api/auth/request-link/", {"email": kamil.email}, JSON)
    login = re.search(r"token=([\w-]+)", str(mail.outbox[-1].body))
    assert login is not None
    assert (
        client.post("/api/auth/delete-account/", {"token": login.group(1)}, JSON).status_code == 400
    )
    kamil.refresh_from_db()
    assert kamil.removed_at is None


def test_an_unpaid_bill_blocks_the_deletion_until_it_is_paid(
    apartment: Apartment, kamil: User, api: Callable[[User], Client]
) -> None:
    """H2 of stage 10: the owner's claim stays; a draft period does not count."""
    stay = kamil.tenancies.get()
    shares = []
    for month, status in ((5, BillingPeriod.Status.PUBLISHED), (6, BillingPeriod.Status.DRAFT)):
        period = BillingPeriod.objects.create(
            apartment=apartment,
            year=2026,
            month=month,
            date_from=date(2026, month, 1),
            date_to=date(2026, month, 28),
            days_in_month=30,
            label=f"{month:02}/2026",
            status=status,
        )
        shares.append(
            UtilityParticipantShare.objects.create(
                billing_period=period,
                tenancy=stay,
                days_present=28,
                room_weight_snapshot=Decimal("0.5000"),
                effective_weight_snapshot=Decimal("0.5000"),
                media_total=Decimal("100.00"),
                grand_total=Decimal("100.00"),
                amount_paid=Decimal("40.00"),
                remaining_amount=Decimal("60.00"),
                payment_status=UtilityParticipantShare.PaymentStatus.PARTIAL,
            )
        )
    client = api(kamil)
    state = client.get("/api/auth/me/deletion/").json()
    assert state == {
        "blockers": [{"code": "account_has_unpaid_shares", "apartments": ["Na Krzywka"]}]
    }
    refused = client.post("/api/auth/me/delete-request/")
    assert (refused.status_code, refused.json()["code"]) == (409, "account_has_unpaid_shares")

    UtilityParticipantShare.objects.filter(pk=shares[0].pk).update(
        payment_status=UtilityParticipantShare.PaymentStatus.PAID, remaining_amount=0
    )
    assert client.get("/api/auth/me/deletion/").json() == {"blockers": []}
