"""A share's bill as a PDF in Polish or English (design N25): the period and the meter reading
date, the utilities with their tariffs and readings, the totals, the transfer data and the ZBP
QR code for what is left to pay.

``bill()`` gathers the translated, formatted texts (tested directly); ``render()`` lays them out
with the shared blocks of ``apps/core/pdf.py`` (ReportLab, DejaVu Sans for the Polish letters).
"""

import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.utils import translation
from django.utils.text import slugify
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Spacer, Table, TableStyle

from apps.accounts.naming import person_name
from apps.core import pdf
from apps.core.errors import ApiError
from apps.utilities.models import BillingPeriod, TariffComponent, UtilityParticipantShare
from apps.utilities.services import payment_qr

ZERO = Decimal(0)
DASH = pdf.DASH
Kind = TariffComponent.Kind

TEXT: dict[str, dict[str, str]] = {
    "pl": {
        "title": "Rozliczenie mediów {label}",
        "title_rent": "Rozliczenie mediów i najmu {label}",
        "draft": "PROJEKT: okres nie jest opublikowany, kwoty mogą się jeszcze zmienić",
        "apartment": "Mieszkanie",
        "tenant": "Lokator",
        "period": "Okres",
        "day": "{days} dzień pobytu",
        "days": "{days} dni pobytu",
        "reading_date": "Data spisu liczników",
        "due_date": "Termin płatności",
        "utilities": "Media",
        "utility": "Medium",
        "tariff": "Taryfa",
        "usage": "Zużycie",
        "apartment_cost": "Koszt mieszkania",
        "your_share": "Twój udział",
        "manual": "ustalony ręcznie",
        "opted_out": "wyłączone",
        "readings": "Odczyty liczników",
        "meter": "Licznik",
        "before": "Stan przed",
        "after": "Stan po",
        "difference": "Różnica",
        "tariffs": "Składniki taryf (ceny netto)",
        "component": "Składnik",
        "net_price": "Cena netto",
        "vat": "VAT",
        "unit": "jedn.",
        "VARIABLE_UNIT": "/ {unit}",
        "FIXED_MONTHLY_PRORATED": "/ mies. (za dni okresu)",
        "FIXED_MONTHLY_FLAT": "/ mies.",
        "PER_PERSON": "/ os.",
        "media_total": "Media razem",
        "rent": "Najem",
        "adjustment": "Korekta",
        "grand_total": "Razem",
        "paid": "Wpłacono",
        "remaining": "Pozostało do zapłaty",
        "payment": "Płatność",
        "account": "Numer konta",
        "recipient": "Odbiorca",
        "transfer_title": "Tytuł przelewu",
        "amount": "Kwota",
        "blik": "BLIK na telefon",
        "status": "Status",
        "paid_in_full": "Opłacone w całości",
        "scan": "Zeskanuj kod w aplikacji banku",
        "footer": "{app} \N{MIDDLE DOT} wygenerowano {today}",
        "currency": "zł",
    },
    "en": {
        "title": "Utility bill {label}",
        "title_rent": "Utility and rent bill {label}",
        "draft": "DRAFT: the period is not published, the amounts may still change",
        "apartment": "Apartment",
        "tenant": "Tenant",
        "period": "Period",
        "day": "{days} day of stay",
        "days": "{days} days of stay",
        "reading_date": "Meter reading date",
        "due_date": "Payment due",
        "utilities": "Utilities",
        "utility": "Utility",
        "tariff": "Tariff",
        "usage": "Usage",
        "apartment_cost": "Apartment cost",
        "your_share": "Your share",
        "manual": "set manually",
        "opted_out": "opted out",
        "readings": "Meter readings",
        "meter": "Meter",
        "before": "Before",
        "after": "After",
        "difference": "Difference",
        "tariffs": "Tariff components (net prices)",
        "component": "Component",
        "net_price": "Net price",
        "vat": "VAT",
        "unit": "unit",
        "VARIABLE_UNIT": "/ {unit}",
        "FIXED_MONTHLY_PRORATED": "/ month (prorated)",
        "FIXED_MONTHLY_FLAT": "/ month",
        "PER_PERSON": "/ person",
        "media_total": "Utilities total",
        "rent": "Rent",
        "adjustment": "Adjustment",
        "grand_total": "Total",
        "paid": "Paid",
        "remaining": "Left to pay",
        "payment": "Payment",
        "account": "Account number",
        "recipient": "Recipient",
        "transfer_title": "Transfer title",
        "amount": "Amount",
        "blik": "BLIK to phone",
        "status": "Status",
        "paid_in_full": "Paid in full",
        "scan": "Scan the code in your banking app",
        "footer": "{app} \N{MIDDLE DOT} generated {today}",
        "currency": "PLN",
    },
}


@dataclass(frozen=True)
class Section:
    """A table of the bill; ``key`` picks its column layout, the first row is the header."""

    key: str
    heading: str
    rows: list[list[str]]


@dataclass(frozen=True)
class Bill:
    """Everything the PDF says, translated and formatted."""

    title: str
    notice: str
    info: list[tuple[str, str]]
    sections: list[Section]
    totals: list[tuple[str, str]]
    payment_heading: str
    payment: list[tuple[str, str]]
    qr_payload: str
    qr_caption: str
    footer: str


def _grouped(iban: str) -> str:
    return " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))


def bill(share: UtilityParticipantShare, language: str, today: date) -> Bill:
    """The content of the PDF of a share in ``language`` (pl or en)."""
    language = language if language in TEXT else "pl"
    t = TEXT[language]
    period = share.billing_period
    apartment = period.apartment
    draft = period.status == BillingPeriod.Status.DRAFT
    entries = period.entries.select_related("utility_service", "tariff_version").prefetch_related(
        "tariff_version__components", "readings__meter"
    )
    excluded = set(share.excluded_services_json)

    with translation.override(language):

        def money(value: Decimal) -> str:
            return pdf.money(value, language)

        utilities = [[t["utility"], t["tariff"], t["usage"], t["apartment_cost"], t["your_share"]]]
        readings = [[t["meter"], t["before"], t["after"], t["difference"]]]
        tariffs = [[t["tariff"], t["component"], t["net_price"], t["vat"]]]
        for entry in entries:
            service, tariff = entry.utility_service, entry.tariff_version
            if entry.override_cost_gross is None:
                cost = money(entry.calculated_cost_gross or ZERO)
            else:
                cost = f"{money(entry.override_cost_gross)} ({t['manual']})"
            mine = money(Decimal(share.media_breakdown_json.get(str(service.pk), "0")))
            if service.pk in excluded:
                mine = f"{mine} ({t['opted_out']})"
            usage = entry.calculated_usage
            if not entry.readings.all() and entry.manual_quantity is None:
                usage = None  # nothing measured (trash, Internet): stored as 0
            unit = service.unit.replace("m3", "m³").replace("m2", "m²")
            utilities.append(
                [
                    service.name,
                    tariff.name,
                    DASH if usage is None else f"{pdf.number(usage)} {unit}".strip(),
                    cost,
                    mine,
                ]
            )
            for reading in entry.readings.all():
                readings.append(
                    [
                        reading.meter.name,
                        pdf.number(reading.value_before),
                        pdf.number(reading.value_after),
                        pdf.number(reading.value_after - reading.value_before),
                    ]
                )
            for i, component in enumerate(tariff.components.all()):
                basis = t[component.component_type].format(unit=service.unit or t["unit"])
                if component.component_type == Kind.VARIABLE_UNIT and tariff.conversion_factor != 1:
                    # charged price x usage x factor (gas: m3 to kWh)
                    factor = pdf.number(tariff.conversion_factor, 0, 5)
                    basis = f"\N{MULTIPLICATION SIGN} {factor} {basis}"
                tariffs.append(
                    [
                        tariff.name if i == 0 else "",
                        component.name,
                        f"{pdf.number(component.unit_price_net, 2, 6)} {t['currency']} {basis}",
                        f"{pdf.number(tariff.vat_rate * 100, 0, 2)}%" if i == 0 else "",
                    ]
                )

        totals = []
        if period.include_rent or share.rent_amount or share.manual_adjustment:
            totals.append((t["media_total"], money(share.media_total)))
            if period.include_rent or share.rent_amount:
                totals.append((t["rent"], money(share.rent_amount)))
            if share.manual_adjustment:
                totals.append((t["adjustment"], money(share.manual_adjustment)))
        totals += [
            (t["grand_total"], money(share.grand_total)),
            (t["paid"], money(share.amount_paid)),
            (t["remaining"], money(share.remaining_amount)),
        ]

        payment: list[tuple[str, str]] = []
        qr = ""
        if share.remaining_amount > 0:
            if apartment.bank_account_iban:
                payment.append((t["account"], _grouped(apartment.bank_account_iban)))
            payment += [
                (t["recipient"], payment_qr.recipient(apartment)),
                (t["transfer_title"], share.transfer_title or DASH),
                (t["amount"], money(share.remaining_amount)),
            ]
            if apartment.blik_phone:
                payment.append((t["blik"], apartment.blik_phone))
            try:
                qr = "" if draft else payment_qr.share_payload(share)
            except ApiError:  # no Polish account, or more than a ZBP code holds
                qr = ""
        else:
            payment.append((t["status"], t["paid_in_full"]))

    stay = share.tenancy
    sections = [
        Section("utilities", t["utilities"], utilities),
        Section("readings", t["readings"], readings),
        Section("tariffs", t["tariffs"], tariffs),
    ]
    return Bill(
        title=t["title_rent" if period.include_rent else "title"].format(label=period.label),
        notice=t["draft"] if draft else "",
        info=[
            (t["apartment"], ", ".join(x for x in (apartment.name, apartment.address) if x)),
            (t["tenant"], f"{person_name(stay.user, language)} ({stay.room.name})"),
            (
                t["period"],
                f"{pdf.day(period.date_from)} \N{EN DASH} {pdf.day(period.date_to)}, "
                + t["day" if share.days_present == 1 else "days"].format(days=share.days_present),
            ),
            (t["reading_date"], pdf.day(period.reading_date)),
            (t["due_date"], pdf.day(share.due_date)),
        ],
        sections=[s for s in sections if len(s.rows) > 1],
        totals=totals,
        payment_heading=t["payment"],
        payment=payment,
        qr_payload=qr,
        qr_caption=t["scan"],
        footer=t["footer"].format(app=settings.APP_NAME, today=pdf.day(today)),
    )


def filename(share: UtilityParticipantShare) -> str:
    period = share.billing_period
    return f"{slugify(settings.APP_NAME) or 'bill'}-{period.year}-{period.month:02d}-{share.pk}.pdf"


# --- Layout (the shared blocks of apps/core/pdf.py) -------------------------------------------

QR_SIZE = 38 * mm
# Column widths (shares of pdf.WIDTH) and the right-aligned (number) columns of each section
LAYOUT: dict[str, tuple[list[float], set[int]]] = {
    "utilities": ([0.21, 0.23, 0.15, 0.22, 0.19], {2, 3, 4}),
    "readings": ([0.40, 0.20, 0.20, 0.20], {1, 2, 3}),
    "tariffs": ([0.24, 0.30, 0.36, 0.10], {2, 3}),
}


def _qr(payload: str) -> Drawing:
    """The QR code as vector rectangles (one per run of dark modules in a row)."""
    rows = [list(row) for row in payment_qr.qr_code(payload).matrix_iter(border=4)]
    module = QR_SIZE / len(rows)
    drawing = Drawing(QR_SIZE, QR_SIZE)
    for y, row in enumerate(rows):
        top = QR_SIZE - (y + 1) * module
        x = 0
        while x < len(row):
            if not row[x]:
                x += 1
                continue
            start = x
            while x < len(row) and row[x]:
                x += 1
            run = Rect(start * module, top, (x - start) * module, module)
            run.fillColor, run.strokeColor = colors.black, None
            drawing.add(run)
    return drawing


def _payment(content: Bill) -> Table:
    label = 35 * mm
    cell = pdf.WIDTH - QR_SIZE - 4 * mm if content.qr_payload else pdf.WIDTH
    # The details sit in the first cell, which keeps 6 pt of right padding
    cells: list[object] = [pdf.pairs(content.payment, (label, cell - label - 6), pdf.BODY)]
    widths = [cell]
    if content.qr_payload:
        cells.append([_qr(content.qr_payload), pdf.p(content.qr_caption, pdf.CAPTION)])
        widths.append(QR_SIZE + 4 * mm)
    table = Table([cells], colWidths=widths, hAlign="LEFT")
    table.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 0)])
    )
    return table


def render(content: Bill) -> bytes:
    """The A4 PDF of a bill: what to pay first, the readings and tariff components after it."""
    buffer = io.BytesIO()
    document = pdf.document(buffer, content.title)
    story: list[Flowable] = [pdf.p(content.title, pdf.TITLE)]
    if content.notice:
        story.append(pdf.p(content.notice, pdf.NOTICE))
    story += [
        Spacer(1, 3 * mm),
        pdf.pairs(content.info, (45 * mm, pdf.WIDTH - 45 * mm), pdf.BODY),
    ]
    details = []
    for section in content.sections:
        flowables = [
            pdf.p(section.heading, pdf.HEADING),
            pdf.grid(section.rows, *LAYOUT[section.key]),
        ]
        if section.key == "utilities":
            story += flowables
        else:
            details += flowables
    story += [Spacer(1, 4 * mm), pdf.totals(content.totals)]
    story += [pdf.p(content.payment_heading, pdf.HEADING), _payment(content), *details]
    footer = pdf.footer(content.footer)
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
