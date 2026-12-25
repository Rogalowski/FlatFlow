"""FlatFlow settings. Deployment-specific values come from ``backend/.env`` (django-environ).

Under pytest (or with ``FLATFLOW_TEST_PROFILE=1``, used by the gate's mypy step) the profile in
``config/test_profile.py`` replaces every key except the database ones.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit

import environ
from django.utils.csp import CSP

from config.test_profile import TEST_ENV

BASE_DIR = Path(__file__).resolve().parent.parent

environ.Env.read_env(BASE_DIR / ".env")
if "PYTEST_VERSION" in os.environ or os.environ.get("FLATFLOW_TEST_PROFILE") == "1":
    os.environ.update(TEST_ENV)
env = environ.Env()

SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
SITE_URL = env("SITE_URL").rstrip("/")
APP_NAME = env("APP_NAME", default="Mieszkownik")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "config",  # before staticfiles, so its runserver (default port 40088) wins
    "django.contrib.staticfiles",
    "django_vite",
    "apps.accounts",
    "apps.apartments",
    "apps.utilities",
    "apps.notifications",
    "apps.expenses",
    "apps.cleaning",
    "apps.maintenance",
    "apps.waste",
    "apps.audit",
    "apps.usage",
    "apps.demo",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.WithoutWwwMiddleware",
    # Content-Security-Policy with a nonce per response (SECURE_CSP below; B2 of stage 9)
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "config.middleware.PermissionsPolicyMiddleware",
    # Before the CSRF check, the first one to read a body
    "config.middleware.RequestSizeMiddleware",
    # Static files (admin, the frontend build) straight from gunicorn, before sessions and the rest
    "whitenoise.middleware.WhiteNoiseMiddleware",
    # After the static files (a page loads dozens of them), before anything asks the database
    "config.middleware.RequestRateMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.csp",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("CONN_MAX_AGE", default=0)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
_statement_timeout_ms = env.int("DB_STATEMENT_TIMEOUT_MS", default=0)
if _statement_timeout_ms and DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql":
    DATABASES["default"].setdefault("OPTIONS", {})["options"] = (
        f"-c statement_timeout={_statement_timeout_ms}"
    )

AUTH_USER_MODEL = "accounts.User"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "pl"
LANGUAGES = [("pl", "Polski"), ("en", "English")]
TIME_ZONE = "Europe/Warsaw"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# The Vue app (frontend/): with DEBUG its scripts come from the Vite dev server (pnpm dev, HMR),
# otherwise from the build manifest (pnpm build). Same STATIC_URL base as vite.config.ts
FRONTEND_DIR = BASE_DIR.parent / "frontend"
VITE_DEV_SERVER_PORT = 40089
DJANGO_VITE = {
    "default": {
        "dev_mode": DEBUG,
        "dev_server_port": VITE_DEV_SERVER_PORT,
        "manifest_path": FRONTEND_DIR / "dist" / ".vite" / "manifest.json",
    }
}
# Content-Security-Policy (B2 of stage 9): scripts and stylesheets only from the site, inline
# ones only with the response's nonce (the django-vite tags carry it); Vue's :style bindings and
# Chart.js write styles through the CSSOM, which the policy allows. With DEBUG the scripts, styles
# and the HMR socket of the Vite dev server as well (its injected <style> takes the nonce from the
# csp-nonce meta tag)
_VITE_DEV = [f"http://localhost:{VITE_DEV_SERVER_PORT}"] if DEBUG else []
# Cloudflare Turnstile on the sign-up form (G10 of stage 16); both empty = no check. Its script
# comes with our nonce; the check itself runs in a frame of Cloudflare
TURNSTILE_SITE_KEY = env("TURNSTILE_SITE_KEY", default="").strip()
TURNSTILE_SECRET_KEY = env("TURNSTILE_SECRET_KEY", default="").strip()
_TURNSTILE = ["https://challenges.cloudflare.com"] if TURNSTILE_SITE_KEY else []
# Umami Cloud counts the visits to the pages open without a login (G13 of stage 16): the id of our
# site there, which every visitor may see; empty = off, as in development
UMAMI_WEBSITE_ID = (
    "" if DEBUG else env("UMAMI_WEBSITE_ID", default="a01e45e7-6f96-4a18-a5da-6db90e02f29c").strip()
)
_UMAMI = ["https://gateway.umami.is"] if UMAMI_WEBSITE_ID else []
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, CSP.NONCE, *_VITE_DEV],
    "style-src": [CSP.SELF, CSP.NONCE, *_VITE_DEV],
    "img-src": [CSP.SELF, "data:"],
    "font-src": [CSP.SELF, *_VITE_DEV],
    "connect-src": [
        CSP.SELF,
        *_VITE_DEV,
        *([f"ws://localhost:{VITE_DEV_SERVER_PORT}"] if DEBUG else []),
        *_UMAMI,
    ],
    "frame-src": [CSP.SELF, *_TURNSTILE],
    "frame-ancestors": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "object-src": [CSP.NONE],
}
# On the server collectstatic copies the build next to the admin files and WhiteNoise serves them
# (with gzip copies), indexed when gunicorn starts. Builds of earlier deploys stay, so a tab still
# showing an older page keeps loading its scripts
STATICFILES_DIRS = [FRONTEND_DIR / "dist"]
if DEBUG:  # icons and photos without a build, or while `pnpm build` replaces dist
    STATICFILES_DIRS.append(FRONTEND_DIR / "public")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
# Vite puts a content hash in every file name under assets/: cached for good, not for 60 seconds
WHITENOISE_IMMUTABLE_FILE_TEST = r"^/static/assets/.+-[\w-]{8}\.\w+$"

# Session cookie: HttpOnly (Django default), Secure outside DEBUG, SameSite=Lax, 30 days
SESSION_COOKIE_AGE = env.int("SESSION_COOKIE_AGE", default=2592000)
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG


def session_cookie_name(secure: bool, site_url: str) -> str:
    """On the server (https) the session cookie takes the __Host- prefix: only this host may set
    it, so a page on another subdomain of the shared domain cannot plant a session (H3 of stage
    10). The prefix needs the Secure flag, so not without it (development over http)."""
    return "__Host-sessionid" if secure and site_url.startswith("https://") else "sessionid"


SESSION_COOKIE_NAME = session_cookie_name(SESSION_COOKIE_SECURE, SITE_URL)

# DEBUG prints mails (and the Magic Link in them) to the console. Django 6.1 MAILERS format; the
# .env keys keep their EMAIL_* names
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.console.EmailBackend"
        if DEBUG
        else "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {}
        if DEBUG
        else {
            "host": env("EMAIL_HOST", default="localhost"),
            "port": env.int("EMAIL_PORT", default=587),
            "username": env("EMAIL_HOST_USER", default=""),
            "password": env("EMAIL_HOST_PASSWORD", default=""),
            "use_tls": env.bool("EMAIL_USE_TLS", default=True),
            # seconds; without it a hung SMTP server blocks a request or the reminders forever
            "timeout": env.int("EMAIL_TIMEOUT", default=20),
        },
    }
}
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Mieszkownik <noreply@localhost>")

# Logs to stderr: the runserver console, journald behind gunicorn. Without DEBUG Django's default
# sends the traceback of a 500 only by mail to ADMINS (none here), so the "django" logger is routed
# to stderr as well
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "apps": {"handlers": ["console"], "level": "INFO"},
        "config": {"handlers": ["console"], "level": "INFO"},
        "django": {"handlers": ["console"], "level": "INFO" if DEBUG else "ERROR"},
        # A refused CSRF check ("Forbidden (CSRF ...): <path>"), with session auth and without:
        # a security event (B17 of stage 9), through the "django" handler
        "django.security.csrf": {"level": "WARNING"},
        # The gunicorn port is also open straight from the internet (mikr.us forwards it):
        # scanners with a foreign Host header get 400 without an error line each
        "django.security.DisallowedHost": {"handlers": [], "propagate": False},
    },
}

# FlatFlow
ALLOW_PUBLIC_SIGNUP = env.bool("ALLOW_PUBLIC_SIGNUP", default=False)
# The public demo (stage 14): anybody gets an own copy of the example apartments for a day
ALLOW_DEMO = env.bool("ALLOW_DEMO", default=False)
# 15 minutes also in the texts of the app and in frontend/src/lib/pending-login.ts
MAGIC_LINK_LOGIN_TTL_MINUTES = env.int("MAGIC_LINK_LOGIN_TTL_MINUTES", default=15)
MAGIC_LINK_INVITE_TTL_HOURS = env.int("MAGIC_LINK_INVITE_TTL_HOURS", default=24)
MAGIC_LINK_RATE_WINDOW_MINUTES = 10
# Development logs in over and over from one address: 10x the limits there
_RATE_FACTOR = 10 if DEBUG else 1
MAGIC_LINK_RATE_PER_EMAIL = 3 * _RATE_FACTOR
MAGIC_LINK_RATE_PER_IP = 10 * _RATE_FACTOR
# Everything one address asks for but static files; an error counts as ten requests, and what keeps
# the processor busy costs more too (S21 of docs/SECURITY_AUDIT.md, config/middleware.py)
REQUESTS_PER_MINUTE = 300 * _RATE_FACTOR
# Development only: request-link/ also returns the login link and the login page shows it (manual
# and E2E testing without a mailbox). Needs DEBUG and a local SITE_URL, so DEBUG switched on by
# hand on a server never hands out login links; `check --deploy` refuses it as well (E006)
MAGIC_LINK_IN_RESPONSE = DEBUG and urlsplit(SITE_URL).hostname in ("localhost", "127.0.0.1")
# Reverse proxies in front of the app; the client IP is the NUM_PROXIES-th X-Forwarded-For entry
# from the right (0: REMOTE_ADDR)
NUM_PROXIES = env.int("NUM_PROXIES", default=0)
COVER_IMAGE_MAX_BYTES = 5 * 1024 * 1024
# Voluntary donations (stage 13): a plain link in the app and on the public pages, https only
# (check --deploy E009); empty = no link
DONATE_URL = env("DONATE_URL", default="").strip()
# Problems, ideas and questions: shown on the public pages, and the app writes there
CONTACT_EMAIL = env("CONTACT_EMAIL", default="").strip() or "kontakt@mieszkownik.pl"
# The code from Google Search Console ("HTML tag"): proves there that the site is ours
GOOGLE_SITE_VERIFICATION = env("GOOGLE_SITE_VERIFICATION", default="").strip()

# Login with Google (stage 16): an OAuth client from Google Cloud; both empty = no button. Its
# redirect address is SITE_URL + /auth/google
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID", default="").strip()
GOOGLE_CLIENT_SECRET = env("GOOGLE_CLIENT_SECRET", default="").strip()

# Telegram bot of the notifications (K3 of stage 7): both empty = the channel is off
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", default="")
TELEGRAM_BOT_NAME = env("TELEGRAM_BOT_NAME", default="").lstrip("@")
# Fernet keys of the secrets kept in the database (WhatsApp number and key; K4 of stage 7):
# the first encrypts, all decrypt (rotation). Empty = no WhatsApp; required on the server (E008)
FIELD_ENCRYPTION_KEYS = env.list("FIELD_ENCRYPTION_KEYS", default=[])

# HTTPS ends at the proxy, which overwrites X-Forwarded-Proto: trusted only behind one
if NUM_PROXIES:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=False)
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0)
# Both cover every subdomain and are hard to take back: on only when all of them have https
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", default=False)
SECURE_HSTS_PRELOAD = env.bool("SECURE_HSTS_PRELOAD", default=False)
