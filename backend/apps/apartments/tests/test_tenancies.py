from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from apps.accounts.models import MagicLoginToken, User
from apps.apartments.models import Apartment, Room, Tenancy

JSON = "application/json"


def tenancies_url(apartment: Apartment) -> str:
    return f"/api/apartments/{apartment.pk}/tenancies/"


def stay(room: Room, email: str, name: str, **fields: object) -> dict[str, object]:
    return {
        "room_id": room.pk,
        "email": email,
        "display_name": name,
        "start_date": "2026-01-01",
    } | fields


@pytest.fixture
def owner_client(owner: User, api: Callable[[User], Client]) -> Client:
    return api(owner)


def test_new_tenancy_invites_the_tenant_in_their_language(
    apartment: Apartment, rooms: list[Room], owner_client: Client
) -> None:
    rooms[1].base_rent_monthly = Decimal("1000.00")
    rooms[1].save()
    payload = stay(rooms[1], "Kamil@Example.com", "Kamil", preferred_language="en")

    response = owner_client.post(tenancies_url(apartment), payload, content_type=JSON)

    assert response.status_code == 201
    data = response.json()
    assert (data["role"], data["status"], data["monthly_rent"]) == ("TENANT", "ACTIVE", "1000.00")
    assert (data["email"], data["display_name"], data["room_name"]) == (
        "kamil@example.com",
        "Kamil",
        "Pokój 2",
    )
    assert User.objects.get(email="kamil@example.com").preferred_language == "en"
    assert mail.outbox[0].subject == "FlatFlow: invitation to the apartment Na Krzywka"
    assert "Jacek invites you" in str(mail.outbox[0].body)
    token = MagicLoginToken.objects.get(purpose=MagicLoginToken.Purpose.INVITE)
    assert token.apartment_id == apartment.pk
    assert timedelta(hours=23) < token.expires_at - timezone.now() <= timedelta(hours=24)


def test_rent_omitted_copies_the_room_rent_null_means_none(
    apartment: Apartment, rooms: list[Room], owner_client: Client
) -> None:
    rooms[1].base_rent_monthly = Decimal("1000.00")
    rooms[1].save()
    payload = stay(rooms[1], "kamil@example.com", "Kamil", monthly_rent=None, send_invite=False)
    response = owner_client.post(tenancies_url(apartment), payload, content_type=JSON)
    assert response.json()["monthly_rent"] is None
    assert mail.outbox == []


def test_owner_living_in_the_apartment_is_owner_resident(
    apartment: Apartment, rooms: list[Room], owner: User, owner_client: Client
) -> None:
    payload = stay(rooms[0], owner.email, "ignored")
    response = owner_client.post(tenancies_url(apartment), payload, content_type=JSON)
    assert response.json()["role"] == "OWNER_RESIDENT"
    assert response.json()["display_name"] == "Jacek"
    assert mail.outbox == []


def test_a_couple_can_share_a_room(
    apartment: Apartment, rooms: list[Room], owner_client: Client
) -> None:
    url = tenancies_url(apartment)
    for email, name in (("kamil@example.com", "Kamil"), ("ola@example.com", "Ola")):
        response = owner_client.post(url, stay(rooms[1], email, name), content_type=JSON)
        assert response.status_code == 201
    assert Tenancy.objects.filter(room=rooms[1]).count() == 2


def test_a_person_has_one_tenancy_per_apartment_at_a_time(
    apartment: Apartment, rooms: list[Room], owner_client: Client
) -> None:
    url = tenancies_url(apartment)
    first = stay(rooms[1], "kamil@example.com", "Kamil", end_date="2026-09-30")
    owner_client.post(url, first, content_type=JSON)
    overlapping = stay(rooms[2], "kamil@example.com", "Kamil", start_date="2026-09-30")
    response = owner_client.post(url, overlapping, content_type=JSON)
    assert response.status_code == 409
    assert response.json()["code"] == "user_already_resident"

    # Moving to another room the next day is a new stay
    moved = stay(rooms[2], "kamil@example.com", "Kamil", start_date="2026-10-01")
    assert owner_client.post(url, moved, content_type=JSON).status_code == 201


def test_dates_and_room_are_validated(
    apartment: Apartment, rooms: list[Room], owner_client: Client
) -> None:
    url = tenancies_url(apartment)
    backwards = stay(rooms[1], "kamil@example.com", "Kamil", end_date="2025-12-31")
    assert owner_client.post(url, backwards, content_type=JSON).json()["code"] == "invalid_dates"

    rooms[2].is_active = False
    rooms[2].save()
    inactive = stay(rooms[2], "kamil@example.com", "Kamil")
    assert owner_client.post(url, inactive, content_type=JSON).json()["code"] == "room_inactive"

    other = Room.objects.create(
        apartment=Apartment.objects.create(owner=rooms[0].apartment.owner, name="B"), name="X"
    )
    foreign = stay(other, "kamil@example.com", "Kamil")
    assert owner_client.post(url, foreign, content_type=JSON).status_code == 404


def test_future_tenancy_is_scheduled(
    apartment: Apartment, rooms: list[Room], owner_client: Client
) -> None:
    start = (timezone.localdate() + timedelta(days=10)).isoformat()
    payload = stay(rooms[1], "kamil@example.com", "Kamil", start_date=start)
    response = owner_client.post(tenancies_url(apartment), payload, content_type=JSON)
    assert response.json()["status"] == "SCHEDULED"
    assert Tenancy.objects.get().status == Tenancy.Status.SCHEDULED


def test_participant_sees_co_tenants_without_private_fields(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    kamil, mikolaj, krzysiek = (
        make_user(f"{name}@example.com", name.title()) for name in ("kamil", "mikolaj", "krzysiek")
    )
    make_tenancy(krzysiek, rooms[2], date(2025, 1, 1), date(2025, 12, 31), Tenancy.Status.ARCHIVED)
    own = make_tenancy(kamil, rooms[1])
    other = make_tenancy(mikolaj, rooms[2])
    Tenancy.objects.filter(pk__in=[own.pk, other.pk]).update(monthly_rent=Decimal("900"))

    listed = {t["id"]: t for t in api(kamil).get(tenancies_url(apartment)).json()}

    assert set(listed) == {own.pk, other.pk}
    assert (listed[own.pk]["email"], listed[own.pk]["monthly_rent"]) == (
        "kamil@example.com",
        "900.00",
    )
    assert listed[own.pk]["access_revoked"] is None
    assert (listed[other.pk]["email"], listed[other.pk]["monthly_rent"]) == (None, None)
    assert listed[other.pk]["display_name"] == "Mikolaj"


def test_participant_cannot_manage_tenancies(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    kamil = make_user("kamil@example.com")
    own = make_tenancy(kamil, rooms[1])
    client = api(kamil)
    url = tenancies_url(apartment)
    assert (
        client.post(url, stay(rooms[2], "x@example.com", "X"), content_type=JSON).status_code == 403
    )
    assert (
        client.patch(f"{url}{own.pk}/", {"monthly_rent": "1"}, content_type=JSON).status_code == 403
    )
    archive = {"end_date": "2026-09-30"}
    assert client.post(f"{url}{own.pk}/archive/", archive, content_type=JSON).status_code == 403


def test_archive_and_edit(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
) -> None:
    tenancy = make_tenancy(make_user("kamil@example.com"), rooms[1])
    url = f"{tenancies_url(apartment)}{tenancy.pk}/"

    response = owner_client.patch(url, {"monthly_rent": "950.50"}, content_type=JSON)
    assert response.json()["monthly_rent"] == "950.50"

    response = owner_client.post(f"{url}archive/", {"end_date": "2026-09-30"}, content_type=JSON)
    assert (response.json()["status"], response.json()["end_date"]) == ("ARCHIVED", "2026-09-30")
    again = owner_client.post(f"{url}archive/", {"end_date": "2026-09-30"}, content_type=JSON)
    assert again.json()["code"] == "tenancy_archived"

    response = owner_client.patch(url, {"end_date": None}, content_type=JSON)
    assert response.json()["code"] == "invalid_dates"


def test_invitation_can_be_sent_again(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
) -> None:
    url = tenancies_url(apartment)
    tenancy = make_tenancy(make_user("kamil@example.com"), rooms[1])
    assert owner_client.post(f"{url}{tenancy.pk}/invite/").status_code == 204
    assert len(mail.outbox) == 1

    own = make_tenancy(owner, rooms[0])
    assert owner_client.post(f"{url}{own.pk}/invite/").json()["code"] == "owner_tenancy"

    tenancy.status = Tenancy.Status.ARCHIVED
    tenancy.end_date = date(2026, 9, 30)
    tenancy.save()
    assert owner_client.post(f"{url}{tenancy.pk}/invite/").json()["code"] == "tenancy_archived"


def test_invitation_link_logs_the_tenant_in(
    apartment: Apartment, rooms: list[Room], owner_client: Client
) -> None:
    owner_client.post(
        tenancies_url(apartment), stay(rooms[1], "kamil@example.com", "Kamil"), content_type=JSON
    )
    token = str(mail.outbox[0].body).split("token=")[1].split()[0]
    client = Client()
    response = client.post("/api/auth/verify-token/", {"token": token}, content_type=JSON)
    assert response.status_code == 200
    assert response.json()["apartments"] == [
        {"id": apartment.pk, "name": "Na Krzywka", "is_owner": False}
    ]


def test_former_tenant_sees_only_their_own_history(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    kamil, przemek = make_user("kamil@example.com"), make_user("przemek@example.com")
    own = make_tenancy(
        kamil, rooms[1], date(2026, 1, 1), date(2026, 9, 30), Tenancy.Status.ARCHIVED
    )
    make_tenancy(przemek, rooms[1], date(2026, 10, 1))
    listed = api(kamil).get(tenancies_url(apartment)).json()
    assert [t["id"] for t in listed] == [own.pk]


def test_tenancies_of_another_apartment_are_not_found(
    apartment: Apartment,
    owner: User,
    make_user: Callable[..., User],
    owner_client: Client,
    api: Callable[[User], Client],
) -> None:
    other = Apartment.objects.create(owner=owner, name="Loft")
    room = Room.objects.create(apartment=other, name="X")
    foreign = Tenancy.objects.create(
        apartment=other,
        room=room,
        user=make_user("ola@example.com"),
        role=Tenancy.Role.TENANT,
        start_date=date(2026, 1, 1),
        status=Tenancy.Status.ACTIVE,
    )
    url = f"{tenancies_url(apartment)}{foreign.pk}/"
    end = {"end_date": "2026-09-30"}
    assert owner_client.patch(url, {"monthly_rent": "1"}, content_type=JSON).status_code == 404
    for action, body in (("archive", end), ("invite", {}), ("revoke-access", {})):
        assert owner_client.post(f"{url}{action}/", body, content_type=JSON).status_code == 404
    handover = end | {"email": "x@example.com", "display_name": "X"}
    assert owner_client.post(f"{url}replace/", handover, content_type=JSON).status_code == 404
    # A stranger does not learn that the apartment exists
    stranger = api(make_user("obcy@example.com"))
    own_url = f"{tenancies_url(other)}{foreign.pk}/archive/"
    assert stranger.post(own_url, end, content_type=JSON).status_code == 404


def test_invitations_are_rate_limited(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
) -> None:
    tenancy = make_tenancy(make_user("kamil@example.com"), rooms[1])
    url = f"{tenancies_url(apartment)}{tenancy.pk}/invite/"
    for _ in range(3):
        assert owner_client.post(url).status_code == 204
    response = owner_client.post(url)
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"


def test_a_failed_invitation_mail_does_not_fail_the_new_tenancy(
    apartment: Apartment,
    rooms: list[Room],
    owner_client: Client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def smtp_down(*args: object, **kwargs: object) -> None:
        raise ConnectionRefusedError("SMTP down")

    monkeypatch.setattr("apps.accounts.services.send_mail", smtp_down)
    payload = stay(rooms[1], "kamil@example.com", "Kamil")
    response = owner_client.post(tenancies_url(apartment), payload, content_type=JSON)
    assert response.status_code == 201
    assert Tenancy.objects.filter(user__email="kamil@example.com").exists()
