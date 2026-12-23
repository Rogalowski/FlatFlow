"""The month / year report (R4-R7 of stage 8): sums to the grosz, published bills only, what the
viewer may see, both languages, the endpoint's checks."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace
from typing import Any

import pytest
from django.core import mail
from django.test import Client

from apps.accounts.models import User
from apps.apartments.access import get_membership
from apps.apartments.models import Apartment, Room, Tenancy
from apps.expenses.models import SharedExpense
from apps.notifications.models import Notification
from apps.reports import report_pdf, services
from apps.utilities.tests.test_billing import add_entry, media, new_period, publish

__all__ = ["media"]
DASH = "\N{EM DASH}"
TODAY = date(2026, 12, 22)


@pytest.fixture
def house(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> dict[str, Any]:
    """Jacek (owner, resident), Kamil (rent 1000) and Ola (rent 900). August: one published
    period with the rents; October: two published sub-periods; September: a draft."""
    kamil = make_user("kamil@example.com", "Kamil")
    ola = make_user("ola@example.com", "Ola", language="en")
    make_tenancy(owner, rooms[0])
    for person, room, rent in ((kamil, rooms[1], "1000.00"), (ola, rooms[2], "900.00")):
        stay = make_tenancy(person, room)
        Tenancy.objects.filter(pk=stay.pk).update(monthly_rent=D(rent))
    jacek = api(owner)
    august = new_period(jacek, apartment, month=8, include_rent=True)
    add_entry(jacek, apartment, august, utility_service_id=media.internet.pk)
    publish(jacek, apartment, august)
    for start, end in (("2026-10-01", "2026-10-15"), ("2026-10-16", "2026-10-31")):
        part = new_period(
            jacek,
            apartment,
            month=10,
            period_type="PARTIAL_SUBPERIOD",
            date_from=start,
            date_to=end,
        )
        add_entry(jacek, apartment, part, utility_service_id=media.internet.pk)
        publish(jacek, apartment, part)
    draft = new_period(jacek, apartment, month=9)
    add_entry(jacek, apartment, draft, utility_service_id=media.internet.pk)

    def bought(who: User, day: str, amount: str, text: str = "", **extra: Any) -> None:
        SharedExpense.objects.create(
            apartment=apartment,
            paid_by=who,
            created_by=who,
            expense_date=date.fromisoformat(day),
            billing_year=2026,
            amount=D(amount),
            description=text,
            **extra,
        )

    bought(kamil, "2026-08-05", "30.00", "Papier <b> & </para>")
    bought(ola, "2026-08-20", "45.50", "Płyn")
    bought(owner, "2026-08-25", "-5.00", "Zwrot", entry_type="ADJUSTMENT")
    bought(kamil, "2026-09-01", "10.00")
    return {"jacek": owner, "kamil": kamil, "ola": ola}


def content(
    apartment: Apartment,
    user: User,
    month: int | None,
    language: str = "pl",
    scope: services.Scope = "all",
) -> report_pdf.Content:
    membership = get_membership(user, apartment.pk)
    data = services.build(membership, user, 2026, month, scope)
    return report_pdf.content(data, language, TODAY)


def table(part: report_pdf.Part, heading: str) -> list[list[str]]:
    """The rows of a table, thousands separated by a plain space (Polish uses a no-break one)."""
    rows = next(t.rows for t in part.tables if t.heading == heading)
    return [[cell.replace("\xa0", " ") for cell in row] for row in rows]


def test_the_owners_month_adds_up_to_the_grosz_with_rents(
    apartment: Apartment, house: dict[str, Any]
) -> None:
    report = content(apartment, house["jacek"], 8)
    assert report.title == "Raport 08/2026"
    assert report.info[1] == ("Okres", "01.08.2026 \N{EN DASH} 31.08.2026")
    media_part, purchases = report.parts
    assert table(media_part, "Koszty mediów mieszkania") == [
        ["Medium", "Zużycie", "Koszt"],
        ["Internet", DASH, "60,00 zł"],
        ["Suma", "", "60,00 zł"],
    ]
    people = table(media_part, "Podział na osoby (zł)")
    assert people[0] == [
        "Osoba",
        "Dni",
        "Media",
        "Najem",
        "Korekta",
        "Razem",
        "Wpłacono",
        "Pozostało",
    ]
    # Amounts without the currency (it is in the heading): the columns stay narrow
    assert people[2] == ["Kamil", "31", "20,00", "1 000,00", "0,00", "1 020,00", "0,00", "1 020,00"]
    assert people[-1][:3] == ["Suma", "", "60,00"]
    assert people[-1][5] == "1 960,00"  # Jacek 20 + Kamil 1 020 + Ola 920
    assert media_part.note == ""
    entries = table(purchases, "Wpisy")
    assert [row[3] for row in entries[1:]] == ["30,00 zł", "45,50 zł", "-5,00 zł", "70,50 zł"]
    assert entries[1][2] == "Papier <b> & </para>"
    assert report_pdf.render(report).startswith(b"%PDF-")  # the markup stays text
    assert entries[3][2] == "Korekta: Zwrot"
    assert table(purchases, "Suma na osobę") == [
        ["Osoba", "Kwota"],
        ["Ola", "45,50 zł"],
        ["Kamil", "30,00 zł"],
        ["Jacek", "-5,00 zł"],
        ["Suma", "70,50 zł"],
    ]


def test_sub_periods_and_the_year_take_only_published_bills(
    apartment: Apartment, house: dict[str, Any]
) -> None:
    october = content(apartment, house["jacek"], 10, scope="utilities")
    assert october.title == "Raport mediów 10/2026"
    assert len(october.parts) == 1
    periods = table(october.parts[0], "Okresy rozliczeń")
    assert [row[0] for row in periods] == ["Okres", "01.10-15.10.2026", "16.10-31.10.2026", "Suma"]
    assert periods[-1][3] == "60,00 zł"  # 29,03 + 30,97: prorated by days, to the grosz
    assert content(apartment, house["jacek"], 9).parts[0].note == (
        "Brak opublikowanych rozliczeń w tym okresie."  # the draft stays out, even for the owner
    )
    year = content(apartment, house["jacek"], None)
    assert year.title == "Raport za rok 2026"
    assert [row[0] for row in table(year.parts[0], "Okresy rozliczeń")][1:-1] == [
        "08/2026",
        "01.10-15.10.2026",
        "16.10-31.10.2026",
    ]
    assert table(year.parts[1], "Wpisy")[-1] == ["Suma", "", "", "80,50 zł"]


def test_a_resident_sees_the_others_only_as_the_owner_allows(
    apartment: Apartment, house: dict[str, Any]
) -> None:
    def people(choice: str) -> list[list[str]]:
        Apartment.objects.filter(pk=apartment.pk).update(residents_see=choice)
        apartment.refresh_from_db()
        return table(content(apartment, house["kamil"], 8).parts[0], "Podział na osoby (zł)")

    assert [row[0] for row in people("NONE")] == ["Osoba", "Kamil", "Suma"]
    shares = people("SHARES")
    assert [row[0] for row in shares] == ["Osoba", "Jacek", "Kamil", "Ola", "Suma"]
    assert shares[3] == ["Ola", "31", "20,00", DASH, DASH, DASH, DASH, DASH]
    assert shares[2][3] == "1 000,00"  # his own rent
    assert shares[-1][:3] == ["Suma", "", "60,00"]
    assert set(shares[-1][3:]) == {DASH}  # a column with a hidden cell has no sum
    assert content(apartment, house["kamil"], 8).parts[0].note.startswith("Kreska")
    rents = people("SHARES_AND_RENTS")
    assert rents[3][3] == "900,00"
    assert rents[-1][5] == "1 960,00"


def test_english_and_the_endpoint(
    apartment: Apartment,
    house: dict[str, Any],
    make_user: Callable[..., User],
    api: Callable[[User], Client],
) -> None:
    english = content(apartment, house["ola"], 8, language="en")
    assert english.title == "Report 08/2026"
    assert table(english.parts[0], "Split per person (PLN)")[1][2] == "20.00"
    assert english.info[2] == ("Prepared for", "Ola")

    url = f"/api/apartments/{apartment.pk}/reports/pdf/"
    response = api(house["ola"]).get(url, {"year": 2026, "month": 8})
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"] == (
        'attachment; filename="mieszkownik-na-krzywka-report-2026-08.pdf"'
    )
    assert response.content.startswith(b"%PDF-")
    assert b"Report 08/2026" in response.content  # the title in her language
    expenses: dict[str, str | int] = {"year": 2026, "scope": "expenses", "lang": "pl"}
    polish = api(house["jacek"]).get(url, expenses)
    assert polish["Content-Disposition"].endswith('-raport-2026-zakupy.pdf"')

    wrong: list[dict[str, str | int]] = [
        {"year": 2026, "month": 13},
        {"year": 1999},
        {"year": 2026, "scope": "x"},
        {},
    ]
    for bad in wrong:
        refused = api(house["jacek"]).get(url, bad)
        assert (refused.status_code, refused.json()["code"]) == (422, "validation_error")
    stranger = api(make_user("obcy@example.com"))
    assert stranger.get(url, {"year": 2026}).status_code == 404
    stay = Tenancy.objects.get(user=house["ola"])
    Tenancy.objects.filter(pk=stay.pk).update(
        status="ARCHIVED", end_date=date(2026, 10, 31), access_revoked=True
    )
    house["ola"].refresh_from_db()
    revoked = api(house["ola"]).get(url, {"year": 2026})
    assert (revoked.status_code, revoked.json()["code"]) == (403, "access_revoked")


def test_a_month_shows_its_events_and_the_year_its_book(
    apartment: Apartment, house: dict[str, Any]
) -> None:
    """The carry-over and the join equalization belong to the year's book, not to the month
    they are dated in; their text is the kind only (the system wrote a PL / EN description)."""
    SharedExpense.objects.create(
        apartment=apartment,
        paid_by=house["kamil"],
        created_by=house["jacek"],
        expense_date=date(2026, 8, 1),
        billing_year=2026,
        amount=D("12.00"),
        description="Wyrównanie startowe / Join equalization",
        entry_type="JOIN_EQUALIZATION",
    )
    august = table(content(apartment, house["jacek"], 8).parts[1], "Wpisy")
    assert august[-1] == ["Suma", "", "", "70,50 zł"]
    year = table(content(apartment, house["jacek"], None).parts[1], "Wpisy")
    assert ["01.08.2026", "Kamil", "Wyrównanie przy wprowadzce", "12,00 zł"] in year
    assert year[-1] == ["Suma", "", "", "92,50 zł"]


def test_the_bill_notice_links_the_month_report(
    apartment: Apartment, house: dict[str, Any]
) -> None:
    """R9: publishing unlocks the month for the residents; the notice carries the full address
    (the same text goes by e-mail, Telegram and WhatsApp)."""
    notices = Notification.objects.filter(recipient=house["kamil"], event_type="BILL_PUBLISHED")
    notice = notices.order_by("id").first()  # August's (then the two October parts)
    assert notice is not None
    link = f"http://testserver/apartments/{apartment.pk}/reports?year=2026&month=8"
    assert notice.body.endswith(f"Raport miesiąca (PDF): {link}")
    assert any(link in message.body for message in mail.outbox)
