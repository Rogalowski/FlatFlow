import io
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from PIL import Image
from pytest_django import Settings

from apps.accounts.models import User
from apps.apartments import services
from apps.apartments.models import Apartment, Room, Tenancy
from apps.expenses.models import SharedExpense

JSON = "application/json"


def png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "#1B4332").save(buffer, "PNG")
    return buffer.getvalue()


def test_owner_creates_and_updates_an_apartment(owner: User, api: Callable[[User], Client]) -> None:
    client = api(owner)
    response = client.post(
        "/api/apartments/",
        {
            "name": "Na Krzywka",
            "bank_account_iban": "61 1090 1014 0000 0712 1981 2874",
            "blik_phone": "500 600 700",
        },
        content_type=JSON,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["bank_account_iban"] == "PL61109010140000071219812874"
    assert data["blik_phone"] == "500600700"
    assert (data["billing_day"], data["default_payment_due_days"]) == (2, 7)
    assert (data["currency"], data["theme_preset"]) == ("PLN", "MODERN_TOWER")
    assert (data["is_owner"], data["owner_name"], data["cover_image_url"]) == (True, "Jacek", None)

    response = client.patch(
        f"/api/apartments/{data['id']}/",
        {"theme_preset": "LOFT", "transfer_title_template": " Media "},
        content_type=JSON,
    )
    assert response.status_code == 200
    data = response.json()
    assert (data["theme_preset"], data["transfer_title_template"]) == ("LOFT", "Media")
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
    assert me["apartments"] == [
        {
            "id": apartment.pk,
            "name": "Na Krzywka",
            "is_owner": False,
            "manages": [],
            "kind": "RENTAL",
            "modules": ["BILLING", "EXPENSES", "CLEANING", "MAINTENANCE", "WASTE"],
            "week_starts_on": 0,
        }
    ]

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
    assert client.get("/api/auth/me/").json()["can_create_apartment"] is False
    response = client.post("/api/apartments/", {"name": "Moje"}, content_type=JSON)
    assert response.status_code == 403
    assert response.json()["code"] == "apartment_creation_not_allowed"

    # An owner of one apartment may add another; with public signup anyone may
    owner_client = api(apartment.owner)
    assert owner_client.get("/api/auth/me/").json()["can_create_apartment"] is True
    assert (
        owner_client.post("/api/apartments/", {"name": "B"}, content_type=JSON).status_code == 201
    )
    settings.ALLOW_PUBLIC_SIGNUP = True
    assert client.get("/api/auth/me/").json()["can_create_apartment"] is True
    assert client.post("/api/apartments/", {"name": "Moje"}, content_type=JSON).status_code == 201


def test_a_signed_up_user_without_apartments_may_create_one(
    make_user: Callable[..., User], api: Callable[[User], Client], settings: Settings
) -> None:
    """A fresh public-signup account (no staff flag, no apartment) - the SPA reads the flag."""
    settings.ALLOW_PUBLIC_SIGNUP = True
    client = api(make_user("nowy@example.com"))
    me = client.get("/api/auth/me/").json()
    assert me["apartments"] == []
    assert me["can_create_apartment"] is True
    assert (
        client.post("/api/apartments/", {"name": "Pierwsze"}, content_type=JSON).status_code == 201
    )
    assert client.get("/api/auth/me/").json()["apartments"][0]["is_owner"] is True


def test_one_account_makes_only_so_many_apartments(
    apartment: Apartment, api: Callable[[User], Client], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(services, "APARTMENTS_PER_OWNER", 2)
    client = api(apartment.owner)
    answers = [client.post("/api/apartments/", {"name": n}, content_type=JSON) for n in "BC"]
    assert [answer.status_code for answer in answers] == [201, 409]
    assert answers[1].json()["code"] == "apartment_limit"


def test_json_constants_are_not_numbers(owner: User, api: Callable[[User], Client]) -> None:
    body = '{"name": "X", "billing_day": NaN}'
    response = api(owner).post("/api/apartments/", body, content_type=JSON)
    assert response.status_code == 400
    assert response.json()["code"] == "bad_request"


def test_apartment_with_tenancies_cannot_be_deleted(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    client = api(owner)
    tenancy = make_tenancy(make_user("kamil@example.com", "Kamil"), rooms[0])
    make_tenancy(owner, rooms[1])
    response = client.delete(f"/api/apartments/{apartment.pk}/")
    assert response.status_code == 409
    assert response.json()["code"] == "apartment_has_tenancies"

    tenancy.delete()  # the owner's own stay goes with a trial apartment (stage 13)
    assert client.delete(f"/api/apartments/{apartment.pk}/").status_code == 204
    assert not Apartment.objects.exists()
    assert not Room.objects.exists()


def test_purchases_keep_the_apartment_and_its_cover_goes_after_the_delete(
    apartment: Apartment,
    owner: User,
    api: Callable[[User], Client],
    settings: Settings,
    tmp_path: Path,
    django_capture_on_commit_callbacks: Callable[..., Any],
) -> None:
    settings.MEDIA_ROOT = tmp_path
    client = api(owner)
    client.post(
        f"/api/apartments/{apartment.pk}/cover/", {"file": SimpleUploadedFile("a.png", png())}
    )
    expense = SharedExpense.objects.create(
        apartment=apartment,
        paid_by=owner,
        created_by=owner,
        expense_date=date(2026, 3, 1),
        billing_year=2026,
        amount=Decimal("10.00"),
    )
    refused = client.delete(f"/api/apartments/{apartment.pk}/")
    assert (refused.status_code, refused.json()["code"]) == (409, "apartment_has_tenancies")
    assert len(list((tmp_path / "covers").iterdir())) == 1

    expense.delete()
    with django_capture_on_commit_callbacks(execute=True):
        assert client.delete(f"/api/apartments/{apartment.pk}/").status_code == 204
    assert list((tmp_path / "covers").iterdir()) == []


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


def test_a_cover_is_drawn_again_upright_without_exif_and_not_too_big(
    apartment: Apartment,
    owner: User,
    api: Callable[[User], Client],
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """B4 of stage 9: what the phone wrote into the photo (place, camera) does not stay."""
    settings.MEDIA_ROOT = tmp_path
    client = api(owner)
    url = f"/api/apartments/{apartment.pk}/cover/"
    exif = Image.Exif()
    exif[0x0110] = "Phone XYZ"  # camera model
    exif[0x0112] = 6  # orientation: rotate by 90 degrees
    buffer = io.BytesIO()
    Image.new("RGB", (300, 100), "#1B4332").save(
        buffer, "JPEG", exif=exif.tobytes(), comment=b"Krzywka 12, Jacek"
    )
    response = client.post(url, {"file": SimpleUploadedFile("p.jpg", buffer.getvalue())})
    assert response.status_code == 200, response.json()
    stored = tmp_path / "covers" / response.json()["cover_image_url"].rsplit("/", 1)[1]
    with Image.open(stored) as saved:
        assert (saved.format, saved.size) == ("JPEG", (100, 300))  # upright
        assert dict(saved.getexif()) == {}
        assert "comment" not in saved.info

    wide = io.BytesIO()
    Image.new("RGB", (3000, 100), "#2D6A4F").save(wide, "PNG", icc_profile=b"any text")
    response = client.post(url, {"file": SimpleUploadedFile("w.png", wide.getvalue())})
    stored = tmp_path / "covers" / response.json()["cover_image_url"].rsplit("/", 1)[1]
    with Image.open(stored) as saved:
        assert saved.size == (2400, 80)
        assert "icc_profile" not in saved.info  # a PNG would keep it, whatever is in it

    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 4)  # png(): 16 px, a "bomb" over twice that
    bomb = client.post(url, {"file": SimpleUploadedFile("b.png", png())})
    assert (bomb.status_code, bomb.json()["code"]) == (400, "image_dimensions")
    monkeypatch.undo()
    gif = io.BytesIO()
    Image.new("RGB", (4, 4)).save(gif, "GIF")
    other = client.post(url, {"file": SimpleUploadedFile("g.gif", gif.getvalue())})
    assert (other.status_code, other.json()["code"]) == (400, "invalid_image")


def test_a_small_file_with_a_huge_photo(
    apartment: Apartment,
    owner: User,
    api: Callable[[User], Client],
    settings: Settings,
    tmp_path: Path,
) -> None:
    """S27: 13 million pixels in 40 kB. A JPEG is decoded at a reduced scale, the others would be
    whole in the memory of the server."""
    settings.MEDIA_ROOT = tmp_path
    exif = Image.Exif()
    exif[0x0112] = 6
    photo = Image.new("L", (5200, 2500), 90)
    answers = {}
    for kind, options in (("PNG", {}), ("WEBP", {"method": 0}), ("JPEG", {"exif": exif})):
        buffer = io.BytesIO()
        photo.save(buffer, kind, **options)
        answers[kind] = api(owner).post(
            f"/api/apartments/{apartment.pk}/cover/",
            {"file": SimpleUploadedFile("photo", buffer.getvalue())},
        )
    for kind in ("PNG", "WEBP"):
        assert (answers[kind].status_code, answers[kind].json()["code"]) == (
            400,
            "image_dimensions",
        )
    assert answers["JPEG"].status_code == 200, answers["JPEG"].json()
    with Image.open(next((tmp_path / "covers").iterdir())) as saved:
        assert saved.size == (1154, 2400)


def test_the_admin_takes_no_cover(
    apartment: Apartment, make_user: Callable[..., User], api: Callable[[User], Client]
) -> None:
    """There a photo would be kept as it came, not drawn again."""
    staff = api(make_user("admin@example.com", is_staff=True, is_superuser=True))
    for page in ("add", f"{apartment.pk}/change"):
        response = staff.get(f"/admin/apartments/apartment/{page}/")
        assert response.status_code == 200
        assert b'type="file"' not in response.content, page
