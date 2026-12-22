"""Reversible encryption of small secrets kept in the database (K4 of stage 7).

``FIELD_ENCRYPTION_KEYS``: Fernet keys, comma separated; the first one encrypts, all of them
decrypt (to rotate: put a new key first, keep the old one until everything is saved again).
Generate a key: ``python -c "import base64, secrets; print(base64.urlsafe_b64encode(
secrets.token_bytes(32)).decode())"``.
"""

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings

from apps.core.errors import ApiError


class SecretError(Exception):
    """A stored secret no key can open (the key that wrote it is gone)."""


def available() -> bool:
    try:
        _cipher()
    except ApiError:
        return False
    return True


def _cipher() -> MultiFernet:
    keys = [key.strip() for key in settings.FIELD_ENCRYPTION_KEYS if key.strip()]
    try:
        return MultiFernet([Fernet(key) for key in keys])
    except ValueError as exc:  # no key, or one that is not 32 url-safe base64 bytes
        raise ApiError(
            503, "encryption_disabled", "FIELD_ENCRYPTION_KEYS is missing or invalid"
        ) from exc


def encrypt(text: str) -> str:
    return _cipher().encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _cipher().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise SecretError("no key opens the secret") from exc
