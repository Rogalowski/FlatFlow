"""The report as a PDF in Polish or English (R5-R7 of stage 8), with the blocks of the bill
(``apps/core/pdf.py``). ``content()`` gives the texts (tested directly), ``render()`` the bytes."""

import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.utils import formats, translation
from django.utils.text import slugify
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Spacer

from apps.accounts.naming import person_name
from apps.core import pdf
from apps.expenses.models import SharedExpense
from apps.reports.services import Report
from apps.utilities.services.billing import period_total

DASH = pdf.DASH
Entry = SharedExpense.EntryType

TEXT: dict[str, dict[str, str]] = {
    "pl": {
        "all": "Raport {when}",
        "utilities": "Raport mediów {when}",
        "expenses": "Raport zakupów {when}",
        "year": "za rok {year}",
        "apartment": "Mieszkanie",
        "range": "Okres",
        "for": "Przygotowano dla",
        "media": "Media",
        "periods": "Okresy rozliczeń",
        "period": "Okres",
        "dates": "Daty",
        "due": "Termin",
        "cost": "Koszt mediów",
        "costs": "Koszty mediów mieszkania",
        "utility": "Medium",
        "usage": "Zużycie",
        "amount": "Koszt",
        "people": "Podział na osoby",
        "person": "Osoba",
        "days": "Dni",
        "rent": "Najem",
        "adjustment": "Korekta",
        "total": "Razem",
        "paid": "Wpłacono",
        "remaining": "Pozostało",
        "sum": "Suma",
        "no_bills": "Brak opublikowanych rozliczeń w tym okresie.",
        "hidden": (
            "Kreska (\N{EM DASH}) oznacza kwoty, których właściciel nie udostępnia mieszkańcom."
        ),
        "purchases": "Zakupy",
        "entries": "Wpisy",
        "date": "Data",
        "description": "Opis",
        "value": "Kwota",
        "per_person": "Suma na osobę",
        "no_purchases": "Brak zakupów w tym okresie.",
        Entry.PURCHASE: "Zakup",
        Entry.ADJUSTMENT: "Korekta",
        Entry.JOIN_EQUALIZATION: "Wyrównanie przy wprowadzce",
        Entry.YEAR_ROLLOVER: "Przeniesienie z poprzedniego roku",
        "footer": "{app} \N{MIDDLE DOT} wygenerowano {today}",
        "file": "raport",
        "file_utilities": "media",
        "file_expenses": "zakupy",
    },
    "en": {
        "all": "Report {when}",
        "utilities": "Utilities report {when}",
        "expenses": "Purchases report {when}",
        "year": "for {year}",
        "apartment": "Apartment",
        "range": "Period",
        "for": "Prepared for",
        "media": "Utilities",
        "periods": "Billing periods",
        "period": "Period",
        "dates": "Dates",
        "due": "Due",
        "cost": "Utilities cost",
        "costs": "Utility costs of the apartment",
        "utility": "Utility",
        "usage": "Usage",
        "amount": "Cost",
        "people": "Split per person",
        "person": "Person",
        "days": "Days",
        "rent": "Rent",
        "adjustment": "Adjustment",
        "total": "Total",
        "paid": "Paid",
        "remaining": "Left",
        "sum": "Total",
        "no_bills": "No published bills in this period.",
        "hidden": "A dash (\N{EM DASH}) marks amounts the owner does not share with the residents.",
        "purchases": "Purchases",
        "entries": "Entries",
        "date": "Date",
        "description": "Description",
        "value": "Amount",
        "per_person": "Total per person",
        "no_purchases": "No purchases in this period.",
        Entry.PURCHASE: "Purchase",
        Entry.ADJUSTMENT: "Adjustment",
        Entry.JOIN_EQUALIZATION: "Move-in equalization",
        Entry.YEAR_ROLLOVER: "Carried over from last year",
        "footer": "{app} \N{MIDDLE DOT} generated {today}",
        "file": "report",
        "file_utilities": "utilities",
        "file_expenses": "expenses",
    },
}
# Column widths (shares of pdf.WIDTH) and the right-aligned columns
PERIODS = ([0.22, 0.34, 0.18, 0.26], {3})
COSTS = ([0.44, 0.26, 0.30], {1, 2})
PEOPLE_RENT = ([0.19, 0.07, 0.13, 0.12, 0.11, 0.13, 0.12, 0.13], {1, 2, 3, 4, 5, 6, 7})
PEOPLE = ([0.25, 0.09, 0.17, 0.17, 0.15, 0.17], {1, 2, 3, 4, 5})
ENTRIES = ([0.15, 0.22, 0.43, 0.20], {3})
PER_PERSON = ([0.60, 0.40], {1})


@dataclass(frozen=True)
class Grid:
    """A titled table; ``total``: its last row is the sum."""

    heading: str
    rows: list[list[str]]
    layout: tuple[list[float], set[int]]
    total: bool = True


@dataclass(frozen=True)
class Part:
    """One part of the report (Utilities, Purchases): its tables, or a note when empty."""

    heading: str
    tables: list[Grid]
    note: str


@dataclass(frozen=True)
class Content:
    title: str
    info: list[tuple[str, str]]
    parts: list[Part]
    footer: str


def _language(language: str) -> str:
    return language if language in TEXT else "pl"


def content(report: Report, language: str, today: date) -> Content:
    language = _language(language)
    t = TEXT[language]
    when = (
        f"{report.month:02d}/{report.year}" if report.month else t["year"].format(year=report.year)
    )
    apartment = report.apartment

    with translation.override(language):

        def money(value: Decimal | None) -> str:
            return DASH if value is None else pdf.money(value, language)

        def amount(value: Decimal | None) -> str:
            """A sum of the per-person table: its currency is in the heading (narrow columns)."""
            if value is None:
                return DASH
            return formats.number_format(value, 2, use_l10n=True, force_grouping=True)

        def column(values: list[Decimal | None]) -> str:
            """The sum of a column, or a dash when one of its cells is hidden."""
            if any(v is None for v in values):
                return DASH
            return amount(sum((v for v in values if v is not None), Decimal(0)))

        parts: list[Part] = []
        if report.utilities is not None:
            part = report.utilities
            tables: list[Grid] = []
            hidden = False
            family = apartment.is_family
            if part.periods:
                period_rows = [[t["period"], t["dates"], "" if family else t["due"], t["cost"]]]
                costs = [period_total(p) for p in part.periods]
                for period, cost in zip(part.periods, costs, strict=True):
                    period_rows.append(
                        [
                            period.label,
                            f"{pdf.day(period.date_from)} \N{EN DASH} {pdf.day(period.date_to)}",
                            "" if family else pdf.day(period.due_date),
                            money(cost),
                        ]
                    )
                many = len(part.periods) > 1
                if many:
                    period_rows.append([t["sum"], "", "", money(sum(costs, Decimal(0)))])
                tables.append(Grid(t["periods"], period_rows, PERIODS, total=many))

                cost_rows = [[t["utility"], t["usage"], t["amount"]]]
                for line in part.costs:
                    unit = line.unit.replace("m3", "m³").replace("m2", "m²")
                    usage = DASH if line.usage is None else f"{pdf.number(line.usage)} {unit}"
                    cost_rows.append([line.name, usage.strip(), money(line.cost)])
                cost_rows.append(
                    [t["sum"], "", money(sum((c.cost for c in part.costs), Decimal(0)))]
                )
                tables.append(Grid(t["costs"], cost_rows, COSTS))

            if part.people:
                rent = part.with_rent
                head = [t["person"], t["days"], t["media"]]
                head += [t["rent"], t["adjustment"]] if rent else []
                head += [t["total"], t["paid"], t["remaining"]]
                people_rows = [head]
                for sums in part.people:
                    row = [person_name(sums.user, language), str(sums.days), amount(sums.media)]
                    row += [amount(sums.rent), amount(sums.adjustment)] if rent else []
                    row += [amount(sums.total), amount(sums.paid), amount(sums.remaining)]
                    people_rows.append(row)
                    hidden = hidden or sums.total is None
                people = part.people
                footer = [t["sum"], "", amount(sum((s.media for s in people), Decimal(0)))]
                if rent:
                    footer += [
                        column([s.rent for s in people]),
                        column([s.adjustment for s in people]),
                    ]
                footer += [
                    column([s.total for s in people]),
                    column([s.paid for s in people]),
                    column([s.remaining for s in people]),
                ]
                people_rows.append(footer)
                heading = f"{t['people']} ({pdf.CURRENCY[language]})"
                tables.append(Grid(heading, people_rows, PEOPLE_RENT if rent else PEOPLE))
            parts.append(
                Part(
                    t["media"],
                    tables,
                    t["no_bills"] if not part.periods else t["hidden"] if hidden else "",
                )
            )

        if report.expenses is not None:
            expenses = report.expenses
            tables = []
            if expenses.entries:
                entry_rows = [[t["date"], t["person"], t["description"], t["value"]]]
                for entry in expenses.entries:
                    kind = t[entry.entry_type]
                    if entry.entry_type == Entry.PURCHASE:
                        text = entry.description or kind
                    elif entry.entry_type == Entry.ADJUSTMENT:
                        text = f"{kind}: {entry.description}" if entry.description else kind
                    else:  # equalization, carry-over: the system wrote the description (PL / EN)
                        text = kind
                    entry_rows.append(
                        [
                            pdf.day(entry.expense_date),
                            person_name(entry.paid_by, language),
                            text,
                            money(entry.amount),
                        ]
                    )
                entry_rows.append([t["sum"], "", "", money(expenses.total)])
                tables.append(Grid(t["entries"], entry_rows, ENTRIES))
                person_rows = [[t["person"], t["value"]]]
                person_rows += [[person_name(u, language), money(s)] for u, s in expenses.people]
                person_rows.append([t["sum"], money(expenses.total)])
                tables.append(Grid(t["per_person"], person_rows, PER_PERSON))
            note = "" if expenses.entries else t["no_purchases"]
            parts.append(Part(t["purchases"], tables, note))

    return Content(
        title=t[report.scope].format(when=when),
        info=[
            (t["apartment"], ", ".join(x for x in (apartment.name, apartment.address) if x)),
            (t["range"], f"{pdf.day(report.date_from)} \N{EN DASH} {pdf.day(report.date_to)}"),
            (t["for"], person_name(report.viewer, language)),
        ],
        parts=parts,
        footer=t["footer"].format(app=settings.APP_NAME, today=pdf.day(today)),
    )


def render(document_content: Content) -> bytes:
    buffer = io.BytesIO()
    document = pdf.document(buffer, document_content.title)
    story: list[Flowable] = [
        pdf.p(document_content.title, pdf.TITLE),
        Spacer(1, 3 * mm),
        pdf.pairs(document_content.info, (45 * mm, pdf.WIDTH - 45 * mm), pdf.BODY),
    ]
    for part in document_content.parts:
        story += [Spacer(1, 4 * mm), pdf.p(part.heading, pdf.TITLE)]
        for table in part.tables:
            story += [
                pdf.p(table.heading, pdf.HEADING),
                pdf.grid(table.rows, *table.layout, total=table.total),
            ]
        if part.note:
            story += [Spacer(1, 2 * mm), pdf.p(part.note, pdf.CAPTION)]
    footer = pdf.footer(document_content.footer)
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def filename(report: Report, language: str) -> str:
    """``mieszkownik-na-krzywka-raport-2026-11.pdf``; a part only: ``-media`` / ``-zakupy``."""
    t = TEXT[_language(language)]
    parts = [slugify(settings.APP_NAME) or "mieszkownik", slugify(report.apartment.name), t["file"]]
    parts.append(f"{report.year}-{report.month:02d}" if report.month else str(report.year))
    if report.scope != "all":
        parts.append(t[f"file_{report.scope}"])
    return "-".join(p for p in parts if p) + ".pdf"
