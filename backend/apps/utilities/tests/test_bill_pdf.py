"""The bill PDF of a share: content in the reader's language, the QR code, who may download it."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone
from reportlab.graphics.shapes import Rect

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.utilities.models import TariffVersion, TenancyUtilityExclusion, UtilityParticipantShare
from apps.utilities.services import bill_pdf, payment_qr
from apps.utilities.tests.test_billing import add_entry, gas_reading, media, new_period, post
from apps.utilities.tests.test_bills_out import tenant

__all__ = ["media", "tenant"]
DASH = "\N{EM DASH}"


def pdf_url(share: dict[str, Any]) -> str:
    return f"/api/shares/{share['id']}/export-pdf/"


@pytest.fixture
def january(
    apartment: Apartment,
    owner: User,
    tenant: User,
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> dict[str, Any]:
    """January read on 2.02: gas 100 -> 110, trash, Internet without Ola; Ola's share."""
    TenancyUtilityExclusion.objects.create(
        tenancy=Tenancy.objects.get(user=tenant),
        utility_service=media.internet,
        valid_from=date(2026, 1, 1),
    )
    client = api(owner)
    period = new_period(client, apartment, month=1, reading_date="2026-02-02")
    add_entry(client, apartment, period, **gas_reading(media, "110", "100"))
    add_entry(client, apartment, period, utility_service_id=media.trash.pk)
    add_entry(client, apartment, period, utility_service_id=media.internet.pk)
    url = f"/api/apartments/{apartment.pk}/billing-periods/{period['id']}/publish/"
    shares = post(client, url).json()["shares"]
    return dict(next(s for s in shares if s["display_name"] == "Ola"))


def test_the_bill_in_the_tenants_language_with_the_breakdown_and_the_qr_code(
    tenant: User, api: Callable[[User], Client], media: SimpleNamespace, january: dict[str, Any]
) -> None:
    response = api(tenant).get(pdf_url(january))
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"] == (
        f'attachment; filename="kwaternik-2026-01-{january["id"]}.pdf"'
    )
    assert response.content.startswith(b"%PDF-")
    assert b"Utility bill 01/2026" in response.content  # the document title, English for Ola

    share = UtilityParticipantShare.objects.get(pk=january["id"])
    content = bill_pdf.bill(share, "en", date(2026, 2, 3))
    gas = D(january["media_breakdown"][str(media.gas.pk)])
    due = date.fromisoformat(january["due_date"])
    assert (content.title, content.notice) == ("Utility bill 01/2026", "")
    assert content.info == [
        ("Apartment", "Na Krzywka"),
        ("Tenant", "Ola (Pokój 2)"),
        ("Period", "01.01.2026 \N{EN DASH} 31.01.2026, 31 days of stay"),
        ("Meter reading date", "02.02.2026"),
        ("Payment due", f"{due:%d.%m.%Y}"),
    ]
    utilities, readings, tariffs = content.sections
    assert utilities.rows[1:] == [
        ["Gaz", "Gaz", "10", "40.00 PLN", f"{gas} PLN"],
        ["Śmieci", "Śmieci", DASH, "21.60 PLN", "10.80 PLN"],
        ["Internet", "Internet", DASH, "60.00 PLN", "0.00 PLN (opted out)"],
    ]
    assert readings.rows[1:] == [["Gazomierz", "100", "110", "10"]]
    assert tariffs.rows[1:3] == [
        ["Gaz", "VARIABLE_UNIT", "1.00 PLN / unit", "0%"],
        ["", "FIXED_MONTHLY_PRORATED", "30.00 PLN / month (prorated)", ""],
    ]
    left = f"{gas + D('10.80'):.2f} PLN"
    assert content.totals == [("Total", left), ("Paid", "0.00 PLN"), ("Left to pay", left)]
    assert content.payment[0] == ("Account number", "PL61 1090 1014 0000 0712 1981 2874")
    assert content.payment[1:3] == [
        ("Recipient", "Jacek R."),
        ("Transfer title", share.transfer_title),
    ]
    assert content.qr_payload == payment_qr.share_payload(share)
    assert content.footer == "Kwaternik \N{MIDDLE DOT} generated 03.02.2026"


def test_the_bill_in_polish_and_paid_in_full(
    owner: User, tenant: User, api: Callable[[User], Client], january: dict[str, Any]
) -> None:
    polish = api(tenant).get(pdf_url(january) + "?lang=pl")
    assert polish.status_code == 200
    assert b"Utility bill" not in polish.content
    assert api(tenant).get(pdf_url(january) + "?lang=de").status_code == 422

    post(
        api(owner),
        f"/api/shares/{january['id']}/payments/",
        {"amount": january["remaining_amount"], "paid_at": "2026-02-05"},
    )
    share = UtilityParticipantShare.objects.get(pk=january["id"])
    content = bill_pdf.bill(share, "pl", date(2026, 2, 6))
    assert content.title == "Rozliczenie mediów 01/2026"
    utilities, _, tariffs = content.sections
    assert utilities.rows[3][3:] == ["60,00 zł", "0,00 zł (wyłączone)"]
    assert tariffs.rows[2][2] == "30,00 zł / mies. (za dni okresu)"
    assert content.totals[-1] == ("Pozostało do zapłaty", "0,00 zł")
    assert (content.payment, content.qr_payload) == ([("Status", "Opłacone w całości")], "")
    assert bill_pdf.render(content).startswith(b"%PDF-")


def test_who_may_download_a_bill(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    tenant: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
    media: SimpleNamespace,
    january: dict[str, Any],
) -> None:
    piotr = make_user("piotr@example.com", "Piotr")
    make_tenancy(piotr, rooms[2])
    assert api(owner).get(pdf_url(january)).status_code == 200
    assert api(piotr).get(pdf_url(january)).status_code == 404  # a co-tenant's bill
    assert api(make_user("obcy@example.com")).get(pdf_url(january)).status_code == 404

    draft = new_period(api(owner), apartment, month=2)
    add_entry(api(owner), apartment, draft, utility_service_id=media.trash.pk)
    post(api(owner), f"/api/apartments/{apartment.pk}/billing-periods/{draft['id']}/recalculate/")
    share = UtilityParticipantShare.objects.get(billing_period_id=draft["id"], tenancy__user=tenant)
    assert api(tenant).get(f"/api/shares/{share.pk}/export-pdf/").status_code == 404
    assert api(owner).get(f"/api/shares/{share.pk}/export-pdf/").status_code == 200
    content = bill_pdf.bill(share, "pl", date(2026, 3, 1))
    assert content.notice.startswith("PROJEKT")
    assert content.qr_payload == ""  # not final: nothing to scan and pay yet
    assert b"Utility bill" in api(owner).get(pdf_url(january) + "?lang=en").content

    Tenancy.objects.filter(user=tenant).update(
        status="ARCHIVED", end_date=date(2026, 2, 28), access_revoked=True
    )
    assert api(tenant).get(pdf_url(january)).status_code == 403


def test_conversion_factor_rent_adjustment_and_no_bank_account(
    apartment: Apartment,
    owner: User,
    tenant: User,
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> None:
    TariffVersion.objects.filter(utility_service=media.gas).update(conversion_factor=D("11.533"))
    Tenancy.objects.filter(user=tenant).update(monthly_rent=D("1200.00"))
    client = api(owner)
    period = new_period(client, apartment, month=1, include_rent=True)
    add_entry(client, apartment, period, **gas_reading(media, "110", "100"))
    url = f"/api/apartments/{apartment.pk}/billing-periods/{period['id']}/publish/"
    shares = post(client, url).json()["shares"]
    Apartment.objects.filter(pk=apartment.pk).update(bank_account_iban="")
    share = UtilityParticipantShare.objects.get(
        pk=next(s["id"] for s in shares if s["display_name"] == "Ola")
    )
    share.manual_adjustment = D("-5.00")  # as a reopened period would carry it
    share.grand_total += share.manual_adjustment
    share.remaining_amount = share.grand_total

    content = bill_pdf.bill(share, "en", date(2026, 2, 3))
    assert content.title == "Utility and rent bill 01/2026"
    tariffs = content.sections[-1]
    assert tariffs.rows[1][2] == "1.00 PLN \N{MULTIPLICATION SIGN} 11.533 / unit"
    assert [label for label, _ in content.totals] == [
        "Utilities total",
        "Rent",
        "Adjustment",
        "Total",
        "Paid",
        "Left to pay",
    ]
    assert content.totals[1:3] == [("Rent", "1,200.00 PLN"), ("Adjustment", "-5.00 PLN")]
    assert [label for label, _ in content.payment] == ["Recipient", "Transfer title", "Amount"]
    assert content.qr_payload == ""  # no bank account: no code
    assert bill_pdf.render(content).startswith(b"%PDF-")


def test_the_drawn_qr_code_has_exactly_the_dark_modules_of_the_code() -> None:
    payload = "|PL|61109010140000071219812874|014123|Jacek|Media 03/2026 - Kamil|||"
    matrix = [list(row) for row in payment_qr.qr_code(payload).matrix_iter(border=4)]
    drawing = bill_pdf._qr(payload)
    module = bill_pdf.QR_SIZE / len(matrix)
    drawn = set()
    for rect in drawing.contents:
        assert isinstance(rect, Rect)
        y = len(matrix) - 1 - round(rect.y / module)
        start, length = round(rect.x / module), round(rect.width / module)
        drawn |= {(y, x) for x in range(start, start + length)}
    dark = {(y, x) for y, row in enumerate(matrix) for x, cell in enumerate(row) if cell}
    assert drawn == dark


def test_markup_characters_in_names_are_printed_as_text(
    tenant: User, january: dict[str, Any]
) -> None:
    User.objects.filter(pk=tenant.pk).update(display_name="Ola <b> & </para>")
    share = UtilityParticipantShare.objects.get(pk=january["id"])
    content = bill_pdf.bill(share, "en", date(2026, 2, 3))
    assert content.info[1] == ("Tenant", "Ola <b> & </para> (Pokój 2)")
    assert bill_pdf.render(content).startswith(b"%PDF-")


def test_a_deleted_tenant_is_named_so_in_the_pdf(tenant: User, january: dict[str, Any]) -> None:
    """K8 of stage 7: the bill stays; the name says the account is gone, in the PDF's language."""
    User.objects.filter(pk=tenant.pk).update(removed_at=timezone.now())
    share = UtilityParticipantShare.objects.get(pk=january["id"])
    assert bill_pdf.bill(share, "pl", date(2026, 2, 3)).info[1] == (
        "Lokator",
        "Ola (usunięty użytkownik) (Pokój 2)",
    )
    assert bill_pdf.bill(share, "en", date(2026, 2, 3)).info[1][1].startswith("Ola (deleted user)")
