import io
from collections.abc import Callable
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from PIL import Image
from pytest_django import Settings

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy

JSON = "application/json"


def png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "#1B4332").save(buffer, "PNG")
    return buffer.getvalue()


def test_owner_creates_and_updates_an_apartment(owner: User, api: Callable[[User], Client]) -> None:
    client = api(owner)
    response = client.post(
        "/api/apartments/",
        {"name": "Na Krzywka", "bank_account_iban": "61 1090 1014 0000 0712 1981 2874"},
        content_type=JSON,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["bank_account_iban"] == "PL61109010140000071219812874"
    assert (data["billing_day"], data["default_payment_due_days"]) == (2, 7)
    assert (data["currency"], data["theme_preset"]) == ("PLN", "MODERN_TOWER")
    assert (data["is_owner"], data["owner_name"], data["cover_image_url"]) == (True, "Jacek", None)

    response = client.patch(
        f"/api/apartments/{data['id']}/",
        {"theme_preset": "LOFT", "blik_phone": "500 600 700", "bank_account_iban": ""},
        content_type=JSON,
    )
    assert response.status_code == 200
    data = response.json()
    assert (data["theme_preset"], data["blik_phone"], data["bank_account_iban"]) == (
        "LOFT",
        "500600700",
        "",
    )
    assert [a["id"] for a in client.get("/api/apartments/").json()] == [data["id"]]


@pytest.mark.parametrize(
    "payload",
    [
        {"name": ""},
        {"name": "X", "bank_account_iban": "PL61109010140000071219812875"},
        {"name": "X", "blik_phone": "12ab"},
        {"name": "X", "billing_day": 29},
        {"name": "X", "theme_preset": "CASTLE"},
    ],
)
def test_invalid_apartment_data(
    owner: User, api: Callable[[User], Client], payload: dict[str, object]
) -> None:
    response = api(owner).post("/api/apartments/", payload, content_type=JSON)
    assert response.status_code == 422


def test_a_stranger_cannot_see_that_the_apartment_exists(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    client = api(make_user("obcy@example.com"))
    base = f"/api/apartments/{apartment.pk}"
    assert client.get("/api/apartments/").json() == []
    for path in (f"{base}/", f"{base}/rooms/", f"{base}/tenancies/"):
        response = client.get(path)
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"
    assert client.patch(f"{base}/", {"name": "X"}, content_type=JSON).status_code == 404
    assert client.delete(f"{base}/").status_code == 404


def test_participant_reads_but_cannot_change(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    apartment.bank_account_iban = "PL61109010140000071219812874"
    apartment.save()
    kamil = make_user("kamil@example.com", "Kamil")
    make_tenancy(kamil, rooms[1])
    client = api(kamil)

    data = client.get(f"/api/apartments/{apartment.pk}/").json()
    assert (data["is_owner"], data["bank_account_iban"]) == (False, "PL61109010140000071219812874")
    assert [a["id"] for a in client.get("/api/apartments/").json()] == [apartment.pk]
    me = client.get("/api/auth/me/").json()
    assert me["apartments"] == [{"id": apartment.pk, "name": "Na Krzywka", "is_owner": False}]

    response = client.patch(f"/api/apartments/{apartment.pk}/", {"name": "X"}, content_type=JSON)
    assert response.status_code == 403
    assert response.json()["code"] == "owner_required"
    assert client.delete(f"/api/apartments/{apartment.pk}/").status_code == 403


def test_in_private_mode_an_invited_tenant_cannot_create_apartments(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
    settings: Settings,
) -> None:
    kamil = make_user("kamil@example.com")
    make_tenancy(kamil, rooms[1])
    client = api(kamil)
    response = client.post("/api/apartments/", {"name": "Moje"}, content_type=JSON)
    assert response.status_code == 403
    assert response.json()["code"] == "apartment_creation_not_allowed"

    # An owner of one apartment may add another; with public signup anyone may
    assert (
        api(apartment.owner).post("/api/apartments/", {"name": "B"}, content_type=JSON).status_code
        == 201
    )
    settings.ALLOW_PUBLIC_SIGNUP = True
    assert client.post("/api/apartments/", {"name": "Moje"}, content_type=JSON).status_code == 201


def test_json_constants_are_not_numbers(owner: User, api: Callable[[User], Client]) -> None:
    body = '{"name": "X", "billing_day": NaN}'
    response = api(owner).post("/api/apartments/", body, content_type=JSON)
    assert response.status_code == 400
    assert response.json()["code"] == "bad_request"


def test_apartment_with_tenancies_cannot_be_deleted(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    client = api(owner)
    tenancy = make_tenancy(owner, rooms[0])
    response = client.delete(f"/api/apartments/{apartment.pk}/")
    assert response.status_code == 409
    assert response.json()["code"] == "apartment_has_tenancies"

    tenancy.delete()
    assert client.delete(f"/api/apartments/{apartment.pk}/").status_code == 204
    assert not Apartment.objects.exists()
    assert not Room.objects.exists()


def test_cover_image_upload_and_removal(
    apartment: Apartment,
    owner: User,
    api: Callable[[User], Client],
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.MEDIA_ROOT = tmp_path
    client = api(owner)
    url = f"/api/apartments/{apartment.pk}/cover/"

    # The client's file name is not used: no path, no extension trick
    upload = SimpleUploadedFile("../../evil.php.png", png(), content_type="image/png")
    response = client.post(url, {"file": upload})
    assert response.status_code == 200, response.json()
    cover_url = response.json()["cover_image_url"]
    assert cover_url.startswith("/media/covers/")
    assert cover_url.endswith(".png")
    assert "evil" not in cover_url
    first = tmp_path / "covers" / cover_url.rsplit("/", 1)[1]
    assert first.exists()

    response = client.post(url, {"file": SimpleUploadedFile("again.png", png())})
    assert not first.exists()

    response = client.delete(url)
    assert response.json()["cover_image_url"] is None
    assert list((tmp_path / "covers").iterdir()) == []


def test_cover_image_validation(
    apartment: Apartment,
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    rooms: list[Room],
    api: Callable[[User], Client],
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.MEDIA_ROOT = tmp_path
    url = f"/api/apartments/{apartment.pk}/cover/"
    client = api(owner)

    response = client.post(url, {"file": SimpleUploadedFile("x.png", b"<?php echo 1; ?>")})
    assert response.json()["code"] == "invalid_image"

    settings.COVER_IMAGE_MAX_BYTES = 10
    response = client.post(url, {"file": SimpleUploadedFile("x.png", png())})
    assert response.json()["code"] == "image_too_large"

    kamil = make_user("kamil@example.com")
    make_tenancy(kamil, rooms[1])
    response = api(kamil).post(url, {"file": SimpleUploadedFile("x.png", png())})
    assert response.status_code == 403
