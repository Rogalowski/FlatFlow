"""Deterministic, secret-free settings profile used under pytest.

``config/settings.py`` copies ``TEST_ENV`` over the process environment before reading it, so a
test run does not depend on the keys in ``backend/.env``. Only ``DB_KEYS`` come from ``.env`` (or
the process environment): the tests need a real database connection.
"""

DB_KEYS = frozenset({"DATABASE_URL", "CONN_MAX_AGE", "DB_STATEMENT_TIMEOUT_MS"})

TEST_ENV = {
    "APP_NAME": "Mieszkownik",
    "DEBUG": "False",
    "SECRET_KEY": "pytest-only-not-a-secret",
    "ALLOWED_HOSTS": "testserver,localhost",
    "CSRF_TRUSTED_ORIGINS": "http://testserver",
    "SITE_URL": "http://testserver",
    "ALLOW_PUBLIC_SIGNUP": "False",
    "ALLOW_DEMO": "False",
    "SESSION_COOKIE_AGE": "2592000",
    "MAGIC_LINK_LOGIN_TTL_MINUTES": "15",
    "MAGIC_LINK_INVITE_TTL_HOURS": "24",
    "NUM_PROXIES": "0",
    "SECURE_SSL_REDIRECT": "False",
    "SECURE_HSTS_SECONDS": "0",
    "SECURE_HSTS_INCLUDE_SUBDOMAINS": "False",
    "SECURE_HSTS_PRELOAD": "False",
    "DEFAULT_FROM_EMAIL": "Mieszkownik <noreply@testserver>",
    "EMAIL_HOST": "localhost",
    "EMAIL_PORT": "25",
    "EMAIL_HOST_USER": "",
    "EMAIL_HOST_PASSWORD": "",
    "EMAIL_USE_TLS": "False",
    "EMAIL_TIMEOUT": "20",
    "DONATE_URL": "",
    "CONTACT_EMAIL": "kontakt@example.com",
    "GOOGLE_SITE_VERIFICATION": "",
    "GOOGLE_CLIENT_ID": "",
    "GOOGLE_CLIENT_SECRET": "",
    "TURNSTILE_SITE_KEY": "",
    "TURNSTILE_SECRET_KEY": "",
    "UMAMI_WEBSITE_ID": "",
    "TELEGRAM_BOT_TOKEN": "",
    "TELEGRAM_BOT_NAME": "",
    # base64 of 32 ASCII "0" characters: a valid Fernet key, never a real one
    "FIELD_ENCRYPTION_KEYS": "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
}
