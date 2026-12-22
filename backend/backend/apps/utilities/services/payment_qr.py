"""Polish bank-transfer QR code (ZBP recommendation) for the amount still to pay.

Payload: ``NIP|PL|account (26 digits)|amount in grosze (6 digits)|recipient (<=20)|``
``title (<=32)|||``. The format is written from memory of the ZBP recommendation: check it
with a banking app (design N18).
"""

import io
import re
from decimal import Decimal

import segno

from apps.apartments.models import Apartment
from apps.core.errors import ApiError
from apps.utilities.models import UtilityParticipantShare

MAX_GROSZE = 999_999


def _field(value: str, length: int) -> str:
    return re.sub(r"\s+", " ", value.replace("|", " ")).strip()[:length].strip()


def zbp_payload(iban: str, recipient: str, title: str, amount: Decimal) -> str:
    """The text of the QR code; 409 when there is nothing it can encode."""
    if not re.fullmatch(r"PL\d{26}", iban):
        raise ApiError(409, "bank_account_missing", "The apartment has no Polish bank account")
    grosze = int((amount * 100).to_integral_value())
    if grosze <= 0:
        raise ApiError(409, "nothing_to_pay", "Nothing is left to pay")
    if grosze > MAX_GROSZE:
        raise ApiError(409, "amount_too_large", "A ZBP code holds at most 9999.99 zł")
    fields = [
        "",
        "PL",
        iban[2:],
        f"{grosze:06d}",
        _field(recipient, 20),
        _field(title, 32),
        "",
        "",
        "",
    ]
    return "|".join(fields)


def recipient(apartment: Apartment) -> str:
    """Whom the tenants pay: the configured recipient, else the owner."""
    return apartment.bank_recipient_name or apartment.owner.display_name


def share_payload(share: UtilityParticipantShare) -> str:
    """The QR text for what is still left to pay of a share."""
    apartment = share.billing_period.apartment
    return zbp_payload(
        apartment.bank_account_iban,
        recipient(apartment),
        share.transfer_title,
        share.remaining_amount,
    )


def qr_code(payload: str) -> segno.QRCode:
    """Always UTF-8 (segno would pick Latin-1 for text whose only accent is 'ó'), level M."""
    return segno.make_qr(payload, error="m", encoding="utf-8")


def qr_svg(payload: str) -> bytes:
    """SVG with the standard quiet zone of 4 modules."""
    buffer = io.BytesIO()
    qr_code(payload).save(buffer, kind="svg", scale=4)
    return buffer.getvalue()
