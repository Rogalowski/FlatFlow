r"""Write the backend configuration from one template (``TEMPLATE``, every key explained).

    backend\.venv\Scripts\python.exe backend\scripts\init_dev_env.py [--database-url URL]
        backend/.env for local development: random SECRET_KEY (never printed), DEBUG=True,
        SQLite in backend/db.sqlite3 unless --database-url is given. An existing .env is never
        overwritten.
    backend\.venv\Scripts\python.exe backend\scripts\init_dev_env.py --example
        backend/.env.example: the committed template with placeholders (regenerated each run).

``config/tests/test_settings_isolation.py`` checks that ``TEMPLATE`` has every key that
``config/settings.py`` reads and stays ASCII.
"""

import argparse
import base64
import secrets
from pathlib import Path
from urllib.parse import quote

BACKEND = Path(__file__).resolve().parent.parent
# Percent-encoded: the repo path has spaces and an em dash, the file stays ASCII
DEFAULT_DATABASE_URL = f"sqlite:///{quote((BACKEND / 'db.sqlite3').as_posix(), safe='/:')}"
PLACEHOLDER = "CHANGE_ME"
EXAMPLE_DATABASE_URL = f"postgres://flatflow:{PLACEHOLDER}@127.0.0.1:5432/flatflow"

TEMPLATE = """\
# FlatFlow backend configuration (backend/.env), read by config/settings.py (django-environ).
# Never commit backend/.env: it holds secrets. backend/.env.example is the committed template,
# both come from backend/scripts/init_dev_env.py.
# The values are for local development; "Prod:" says what to set on the server.
# Keep the file ASCII only: non-ASCII characters pasted over SSH break it.

# --- Core ---------------------------------------------------------------------------------
# Name of the product: pages, mails, PDF files.
APP_NAME=Mieszkownik
# True: Django error pages, /api/docs, mails (and Magic Links) printed to the runserver
# console and the login link shown on the login page (only with a localhost SITE_URL),
# cookies without the Secure flag (required on http://localhost). Prod: False.
DEBUG=True
# Signs sessions and CSRF tokens: long, random, different on every server; changing it logs
# everybody out. Generate one:
#   backend\\.venv\\Scripts\\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
SECRET_KEY={secret_key}
# Host names the app answers to, comma separated, without scheme or port.
# Prod: mieszkownik.pl,www.mieszkownik.pl (www only redirects to SITE_URL)
ALLOWED_HOSTS=localhost,127.0.0.1
# Origins (scheme://host:port) allowed to send POST / PATCH / DELETE with the session cookie.
# Prod: https://mieszkownik.pl
CSRF_TRUSTED_ORIGINS=http://localhost:40088,http://127.0.0.1:40088,http://localhost:5173
# Public address of the app: the links in mails point here (/auth/magic?token=...).
# Prod: https://mieszkownik.pl
SITE_URL=http://localhost:40088

# Voluntary donations: the https address of a page such as buycoffee.to/<name>. The app and the
# public pages then show a "Buy me a coffee" link; empty = no link.
DONATE_URL=
# Where problems, ideas and questions go: shown on the public pages, and the contact form of the
# app writes there; empty = the address in config/settings.py.
CONTACT_EMAIL=
# Google Search Console, "HTML tag": only the code from content="..."; empty = no tag.
GOOGLE_SITE_VERIFICATION=
# Umami Cloud: the id of the site whose visits it counts (README, server, step 12), only with
# DEBUG=False. A missing line = the id in config/settings.py; empty = nothing is counted.
UMAMI_WEBSITE_ID=

# --- Database -----------------------------------------------------------------------------
# PostgreSQL: postgres://USER:PASSWORD@HOST:5432/DBNAME (USER needs CREATEDB for pytest).
# Percent-encode special characters of the password: @ -> %40, : -> %3A, / -> %2F, # -> %23.
# Interim SQLite: sqlite:///C:/path/to/db.sqlite3 (a space -> %20).
DATABASE_URL={database_url}
# Seconds a database connection is reused (0: a new one per request). Prod: e.g. 60.
CONN_MAX_AGE=0
# PostgreSQL only: cancel queries longer than this many milliseconds (0: no limit).
# Prod: e.g. 30000.
DB_STATEMENT_TIMEOUT_MS=0

# --- Login (Magic Link) -------------------------------------------------------------------
# False: accounts only for invited tenants and the owner from createsuperuser (spec start).
# True: anyone can register as an owner.
ALLOW_PUBLIC_SIGNUP=False
# True: a "Try the demo" button on the home and login pages. Every visitor gets an own copy of
# three example apartments without an e-mail address; it sends nothing and goes after 24 hours.
ALLOW_DEMO=True
# Session length in seconds (2592000 = 30 days, spec).
SESSION_COOKIE_AGE=2592000
# Lifetime of a login link (minutes) and of an invitation link (hours); spec: 15 / 24.
MAGIC_LINK_LOGIN_TTL_MINUTES=15
MAGIC_LINK_INVITE_TTL_HOURS=24
# "Continue with Google": an OAuth client of the type "Web application" from Google Cloud
# (README, server, step 10) with the redirect address <SITE_URL>/auth/google. Both empty = no
# button. The secret never goes to a commit or a log.
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
# Cloudflare Turnstile: keeps bots off the sign-up form (README, server, step 11). Both empty = no
# check. The secret never goes to a commit or a log.
TURNSTILE_SITE_KEY=
TURNSTILE_SECRET_KEY=
# Reverse proxies in front of the app. The rate limit of /api/auth/request-link/ takes the
# client IP from X-Forwarded-For behind them, and with 1 or more Django trusts the https in
# X-Forwarded-Proto. Local: 0. Prod behind the hosting proxy: 1.
NUM_PROXIES=0

# --- HTTPS (production) -------------------------------------------------------------------
# Redirect http:// to https:// (behind the proxy needs NUM_PROXIES=1). Local: False. Prod: True.
SECURE_SSL_REDIRECT=False
# Seconds browsers keep to https only (HSTS). Local: 0. Prod: 31536000 (a year), set once the
# site works over https: a browser that saw it refuses plain http to the domain that long.
SECURE_HSTS_SECONDS=0
# The same for every subdomain. Local: False. Prod: True, once all of them (www too) have a valid
# certificate: a browser that saw it opens none of them without one.
SECURE_HSTS_INCLUDE_SUBDOMAINS=False
# Consent to the list of https-only domains built into browsers (hstspreload.org, where the domain
# is submitted by hand); leaving it takes months. Local: False. Prod: True, as the last step.
SECURE_HSTS_PRELOAD=False

# --- Mail ---------------------------------------------------------------------------------
# Sender of all mails; the SMTP account must be allowed to send as this address.
DEFAULT_FROM_EMAIL=Mieszkownik <noreply@localhost>
# SMTP server, used only with DEBUG=False (with DEBUG=True mails go to the console).
# Port 587 with EMAIL_USE_TLS=True (STARTTLS); port 465 (implicit SSL) is not supported.
EMAIL_HOST=localhost
EMAIL_PORT=587
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
EMAIL_USE_TLS=True
# Seconds to wait for the SMTP server before giving up (the mail is then logged as failed).
EMAIL_TIMEOUT=20

# --- Telegram (optional notification channel) ---------------------------------------------
# A bot made with @BotFather in Telegram (/newbot): its token and its user name (without @).
# Both empty = no Telegram in the app. The token is a secret: never in a commit or a log.
# Prod: the token from BotFather and e.g. MieszkownikNaKrzywkaBot.
TELEGRAM_BOT_TOKEN=
TELEGRAM_BOT_NAME=

# --- Secrets in the database --------------------------------------------------------------
# Fernet keys (comma separated) that encrypt the WhatsApp number and CallMeBot key of users.
# The first one encrypts, all of them decrypt: to rotate, put a new key first and keep the old
# one after it. Losing every key = users enter their WhatsApp data again. Generate one:
#   backend\\.venv\\Scripts\\python.exe -c "from cryptography.fernet import Fernet as F;
#     print(F.generate_key().decode())"   (one line)
# Prod: a new key (different from development), required (check --deploy E008).
FIELD_ENCRYPTION_KEYS={encryption_key}
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Write backend/.env or backend/.env.example.")
    parser.add_argument("--database-url", default=DEFAULT_DATABASE_URL)
    parser.add_argument(
        "--example", action="store_true", help="write the template backend/.env.example"
    )
    parser.add_argument("--output", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.example:
        output = args.output or BACKEND / ".env.example"
        text = TEMPLATE.format(
            secret_key=PLACEHOLDER, database_url=EXAMPLE_DATABASE_URL, encryption_key=PLACEHOLDER
        )
    else:
        output = args.output or BACKEND / ".env"
        if output.exists():
            raise SystemExit(f"{output} already exists - not overwritten")
        text = TEMPLATE.format(
            secret_key=secrets.token_urlsafe(50),
            database_url=args.database_url,
            encryption_key=base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
        )
    output.write_text(text, encoding="ascii")
    print(f"Created {output}")


if __name__ == "__main__":
    main()
