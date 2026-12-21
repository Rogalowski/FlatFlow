"""A share's bill as a PDF in Polish or English (design N25): the period and the meter reading
date, the utilities with their tariffs and readings, the totals, the transfer data and the ZBP
QR code for what is left to pay.

``bill()`` gathers the translated, formatted texts (tested directly); ``render()`` lays them out
with ReportLab. The PDF core fonts have no Polish letters, so DejaVu Sans from
``apps/utilities/fonts`` is embedded.
"""

import io
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from html import escape
from pathlib import Path

from django.conf import settings
from django.utils import formats, translation
from django.utils.text import slugify
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.platypus.doctemplate import BaseDocTemplate

from apps.core.errors import ApiError
from apps.utilities.models import BillingPeriod, TariffComponent, UtilityParticipantShare
from apps.utilities.services import payment_qr

FONTS = Path(__file__).resolve().parent.parent / "fonts"
ZERO = Decimal(0)
DASH = "\N{EM DASH}"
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


def _number(value: Decimal, least: int = 0, most: int = 3) -> str:
    """In the active language, with the decimals the value has, between ``least`` and ``most``
    (rounded half up beyond ``most``: Django's ``number_format`` would cut the digits)."""
    exponent = value.normalize().as_tuple().exponent
    places = min(most, max(least, -exponent if isinstance(exponent, int) else 0))
    value = value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    return formats.number_format(value, places, use_l10n=True)


def _day(value: date | None) -> str:
    return f"{value:%d.%m.%Y}" if value else DASH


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
            amount = formats.number_format(value, 2, use_l10n=True, force_grouping=True)
            return f"{amount} {t['currency']}"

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
                    DASH if usage is None else f"{_number(usage)} {unit}".strip(),
                    cost,
                    mine,
                ]
            )
            for reading in entry.readings.all():
                readings.append(
                    [
                        reading.meter.name,
                        _number(reading.value_before),
                        _number(reading.value_after),
                        _number(reading.value_after - reading.value_before),
                    ]
                )
            for i, component in enumerate(tariff.components.all()):
                basis = t[component.component_type].format(unit=service.unit or t["unit"])
                if component.component_type == Kind.VARIABLE_UNIT and tariff.conversion_factor != 1:
                    # charged price x usage x factor (gas: m3 to kWh)
                    factor = _number(tariff.conversion_factor, 0, 5)
                    basis = f"\N{MULTIPLICATION SIGN} {factor} {basis}"
                tariffs.append(
                    [
                        tariff.name if i == 0 else "",
                        component.name,
                        f"{_number(component.unit_price_net, 2, 6)} {t['currency']} {basis}",
                        f"{_number(tariff.vat_rate * 100, 0, 2)}%" if i == 0 else "",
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
            (t["tenant"], f"{stay.user.display_name} ({stay.room.name})"),
            (
                t["period"],
                f"{_day(period.date_from)} \N{EN DASH} {_day(period.date_to)}, "
                + t["day" if share.days_present == 1 else "days"].format(days=share.days_present),
            ),
            (t["reading_date"], _day(period.reading_date)),
            (t["due_date"], _day(share.due_date)),
        ],
        sections=[s for s in sections if len(s.rows) > 1],
        totals=totals,
        payment_heading=t["payment"],
        payment=payment,
        qr_payload=qr,
        qr_caption=t["scan"],
        footer=t["footer"].format(app=settings.APP_NAME, today=_day(today)),
    )


def filename(share: UtilityParticipantShare) -> str:
    period = share.billing_period
    return f"{slugify(settings.APP_NAME) or 'bill'}-{period.year}-{period.month:02d}-{share.pk}.pdf"


# --- Layout ------------------------------------------------------------------------------------

INK = colors.HexColor("#111815")
GRAY = colors.HexColor("#5C6B64")
FOREST = colors.HexColor("#1B4332")
BORDER = colors.HexColor("#E2E8E5")
TINT = colors.HexColor("#E8F3EE")
AMBER = colors.HexColor("#D97706")
MARGIN = 18 * mm
WIDTH = A4[0] - 2 * MARGIN - 12  # the frame keeps 6 pt of padding on each side
QR_SIZE = 38 * mm
# Column widths (shares of WIDTH) and the right-aligned (number) columns of each section
LAYOUT: dict[str, tuple[list[float], set[int]]] = {
    "utilities": ([0.21, 0.23, 0.15, 0.22, 0.19], {2, 3, 4}),
    "readings": ([0.40, 0.20, 0.20, 0.20], {1, 2, 3}),
    "tariffs": ([0.24, 0.30, 0.36, 0.10], {2, 3}),
}


def _style(size: float = 8.5, *, bold: bool = False, color: colors.Color = INK) -> ParagraphStyle:
    return ParagraphStyle(
        f"bill-{size}-{bold}",
        fontName="DejaVuSans-Bold" if bold else "DejaVuSans",
        fontSize=size,
        leading=size * 1.3,
        textColor=color,
    )


TITLE = _style(15, bold=True, color=FOREST)
HEADING = ParagraphStyle("bill-heading", _style(10, bold=True, color=FOREST), spaceBefore=10)
NOTICE = _style(9, bold=True, color=AMBER)
BODY = _style()
LABEL = _style(color=GRAY)
HEAD = _style(bold=True)
STRONG = _style(9.5, bold=True)
CAPTION = _style(7.5, color=GRAY)
# The right-aligned twin of each style used in number columns
RIGHT = {
    style.name: ParagraphStyle(f"{style.name}-right", style, alignment=TA_RIGHT)
    for style in (BODY, HEAD, STRONG)
}


@cache
def _register_fonts() -> None:
    pdfmetrics.registerFont(TTFont("DejaVuSans", str(FONTS / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(FONTS / "DejaVuSans-Bold.ttf")))


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    """Paragraph text is ReportLab markup: names and titles must not be read as tags."""
    return Paragraph(escape(text, quote=False), style)


def _grid(section: Section) -> Table:
    widths, numbers = LAYOUT[section.key]
    rows = []
    for r, row in enumerate(section.rows):
        style = HEAD if r == 0 else BODY
        rows.append(
            [_p(text, RIGHT[style.name] if c in numbers else style) for c, text in enumerate(row)]
        )
    table = Table(rows, colWidths=[w * WIDTH for w in widths], repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), TINT),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    return table


def _pairs(
    pairs: list[tuple[str, str]], widths: tuple[float, float], value: ParagraphStyle
) -> Table:
    table = Table(
        [[_p(label, LABEL), _p(text, value)] for label, text in pairs],
        colWidths=list(widths),
        hAlign="LEFT",
    )
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
            ]
        )
    )
    return table


def _totals(totals: list[tuple[str, str]]) -> Table:
    rows = [[_p(label, BODY), _p(text, RIGHT[BODY.name])] for label, text in totals[:-1]]
    label, text = totals[-1]
    rows.append([_p(label, STRONG), _p(text, RIGHT[STRONG.name])])
    table = Table(rows, colWidths=[55 * mm, 40 * mm], hAlign="RIGHT")
    table.setStyle(
        TableStyle(
            [
                ("LINEABOVE", (0, -1), (-1, -1), 0.8, FOREST),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return table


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
    cell = WIDTH - QR_SIZE - 4 * mm if content.qr_payload else WIDTH
    # The details sit in the first cell, which keeps 6 pt of right padding
    cells: list[object] = [_pairs(content.payment, (label, cell - label - 6), BODY)]
    widths = [cell]
    if content.qr_payload:
        cells.append([_qr(content.qr_payload), _p(content.qr_caption, CAPTION)])
        widths.append(QR_SIZE + 4 * mm)
    table = Table([cells], colWidths=widths, hAlign="LEFT")
    table.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 0)])
    )
    return table


def _footer(text: str) -> Callable[[Canvas, BaseDocTemplate], None]:
    def draw(canvas: Canvas, document: BaseDocTemplate) -> None:
        canvas.saveState()
        canvas.setFont("DejaVuSans", 7.5)
        canvas.setFillColor(GRAY)
        canvas.drawString(MARGIN, 10 * mm, text)
        canvas.drawRightString(A4[0] - MARGIN, 10 * mm, str(document.page))
        canvas.restoreState()

    return draw


def render(content: Bill) -> bytes:
    """The A4 PDF of a bill: what to pay first, the readings and tariff components after it."""
    _register_fonts()
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=content.title,
        author=settings.APP_NAME,
        creator=settings.APP_NAME,
    )
    story: list[Flowable] = [_p(content.title, TITLE)]
    if content.notice:
        story.append(_p(content.notice, NOTICE))
    story += [Spacer(1, 3 * mm), _pairs(content.info, (45 * mm, WIDTH - 45 * mm), BODY)]
    details = []
    for section in content.sections:
        flowables = [_p(section.heading, HEADING), _grid(section)]
        if section.key == "utilities":
            story += flowables
        else:
            details += flowables
    story += [Spacer(1, 4 * mm), _totals(content.totals)]
    story += [_p(content.payment_heading, HEADING), _payment(content), *details]
    footer = _footer(content.footer)
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
