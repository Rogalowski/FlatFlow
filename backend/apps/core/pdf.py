"""The PDF building blocks of the bill (``utilities/services/bill_pdf.py``) and the reports
(``reports/report_pdf.py``), R8 of stage 8: A4 with ReportLab, the light palette, DejaVu Sans
(the PDF core fonts have no Polish letters; ``apps/core/fonts``), paragraph styles, tables and
the page footer, and the number / date / money formats of both languages.

Every text goes through ``p()``: paragraph text is ReportLab markup, so names and titles are
escaped and never read as tags.
"""

import io
from collections.abc import Callable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from html import escape
from pathlib import Path

from django.conf import settings
from django.utils import formats, translation
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
from reportlab.platypus.doctemplate import BaseDocTemplate

FONTS = Path(__file__).resolve().parent / "fonts"
DASH = "\N{EM DASH}"
CURRENCY = {"pl": "zł", "en": "PLN"}

INK = colors.HexColor("#111815")
GRAY = colors.HexColor("#5C6B64")
FOREST = colors.HexColor("#1B4332")
BORDER = colors.HexColor("#E2E8E5")
TINT = colors.HexColor("#E8F3EE")
AMBER = colors.HexColor("#D97706")
MARGIN = 18 * mm
WIDTH = A4[0] - 2 * MARGIN - 12  # the frame keeps 6 pt of padding on each side


def style(size: float = 8.5, *, bold: bool = False, color: colors.Color = INK) -> ParagraphStyle:
    return ParagraphStyle(
        f"ff-{size}-{bold}",
        fontName="DejaVuSans-Bold" if bold else "DejaVuSans",
        fontSize=size,
        leading=size * 1.3,
        textColor=color,
    )


TITLE = style(15, bold=True, color=FOREST)
HEADING = ParagraphStyle("ff-heading", style(10, bold=True, color=FOREST), spaceBefore=10)
NOTICE = style(9, bold=True, color=AMBER)
BODY = style()
LABEL = style(color=GRAY)
HEAD = style(bold=True)
STRONG = style(9.5, bold=True)
CAPTION = style(7.5, color=GRAY)
# The right-aligned twin of each style used in number columns
RIGHT = {
    s.name: ParagraphStyle(f"{s.name}-right", s, alignment=TA_RIGHT) for s in (BODY, HEAD, STRONG)
}


@cache
def register_fonts() -> None:
    pdfmetrics.registerFont(TTFont("DejaVuSans", str(FONTS / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(FONTS / "DejaVuSans-Bold.ttf")))


def p(text: str, paragraph_style: ParagraphStyle) -> Paragraph:
    """Paragraph text is ReportLab markup: names and titles must not be read as tags."""
    return Paragraph(escape(text, quote=False), paragraph_style)


def grid(
    rows: list[list[str]], widths: list[float], numbers: set[int], *, total: bool = False
) -> Table:
    """A table whose first row is the header; ``widths``: shares of ``WIDTH``; ``numbers``: the
    right-aligned columns; ``total``: the last row is a bold sum under a line."""
    cells = []
    for r, row in enumerate(rows):
        last = total and r == len(rows) - 1 and r > 0
        row_style = HEAD if r == 0 else STRONG if last else BODY
        cells.append(
            [
                p(text, RIGHT[row_style.name] if c in numbers else row_style)
                for c, text in enumerate(row)
            ]
        )
    table = Table(cells, colWidths=[w * WIDTH for w in widths], repeatRows=1, hAlign="LEFT")
    table_style = TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), TINT),
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ]
    )
    if total and len(rows) > 1:
        table_style.add("LINEABOVE", (0, -1), (-1, -1), 0.8, FOREST)
    table.setStyle(table_style)
    return table


def pairs(rows: list[tuple[str, str]], widths: tuple[float, float], value: ParagraphStyle) -> Table:
    table = Table(
        [[p(label, LABEL), p(text, value)] for label, text in rows],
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


def totals(rows: list[tuple[str, str]]) -> Table:
    """Label / amount lines on the right; the last one bold under a line."""
    cells = [[p(label, BODY), p(text, RIGHT[BODY.name])] for label, text in rows[:-1]]
    label, text = rows[-1]
    cells.append([p(label, STRONG), p(text, RIGHT[STRONG.name])])
    table = Table(cells, colWidths=[55 * mm, 40 * mm], hAlign="RIGHT")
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


def footer(text: str) -> Callable[[Canvas, BaseDocTemplate], None]:
    """The text and the page number at the bottom of every page."""

    def draw(canvas: Canvas, document: BaseDocTemplate) -> None:
        canvas.saveState()
        canvas.setFont("DejaVuSans", 7.5)
        canvas.setFillColor(GRAY)
        canvas.drawString(MARGIN, 10 * mm, text)
        canvas.drawRightString(A4[0] - MARGIN, 10 * mm, str(document.page))
        canvas.restoreState()

    return draw


def document(buffer: io.BytesIO, title: str) -> SimpleDocTemplate:
    """An A4 document with the fonts registered; ``title`` goes to the PDF metadata."""
    register_fonts()
    return SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=title,
        author=settings.APP_NAME,
        creator=settings.APP_NAME,
    )


def number(value: Decimal, least: int = 0, most: int = 3) -> str:
    """In the active language, with the decimals the value has, between ``least`` and ``most``
    (rounded half up beyond ``most``: Django's ``number_format`` would cut the digits)."""
    exponent = value.normalize().as_tuple().exponent
    places = min(most, max(least, -exponent if isinstance(exponent, int) else 0))
    value = value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    return formats.number_format(value, places, use_l10n=True)


def day(value: date | None) -> str:
    return f"{value:%d.%m.%Y}" if value else DASH


def money(value: Decimal, language: str) -> str:
    """``1 200,00 zł`` / ``1,200.00 PLN``."""
    with translation.override(language):
        amount = formats.number_format(value, 2, use_l10n=True, force_grouping=True)
    return f"{amount} {CURRENCY.get(language, CURRENCY['pl'])}"
