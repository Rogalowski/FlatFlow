import runpy

import pytest
from django.conf import settings
from django.core.checks import run_checks
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.test import Client, override_settings

from config.checks import check_server_settings, database_without_tls
from config.test_profile import TEST_ENV

SERVER = {
    "DEBUG": False,
    "MAGIC_LINK_IN_RESPONSE": False,
    "NUM_PROXIES": 1,
    "SITE_URL": "https://flatflow.example.pl",
    "ALLOWED_HOSTS": ["flatflow.example.pl"],
    "SECRET_KEY": "s" * 50,
    "DEFAULT_FROM_EMAIL": "Mieszkownik <noreply@flatflow.example.pl>",
    "ALLOW_PUBLIC_SIGNUP": False,
}


def ids() -> set[str]:
    return {message.id for message in check_server_settings() if message.id}


@override_settings(**SERVER)
def test_server_settings_pass() -> None:
    assert ids() == set()


@override_settings(
    **{
        **SERVER,
        "DEBUG": True,
        "MAGIC_LINK_IN_RESPONSE": True,
        "NUM_PROXIES": 0,
        "SITE_URL": "http://other.example.pl",
        "SECRET_KEY": "CHANGE_ME",
        "DEFAULT_FROM_EMAIL": "Mieszkownik <noreply@localhost>",
        "ALLOW_PUBLIC_SIGNUP": True,
        "FIELD_ENCRYPTION_KEYS": ["CHANGE_ME"],
        "DONATE_URL": "buycoffee.to/mieszkownik",
        "GOOGLE_CLIENT_ID": "123.apps.googleusercontent.com",
        "TURNSTILE_SITE_KEY": "0x4AAA",
    }
)
def test_each_misconfiguration_is_reported() -> None:
    assert ids() == {
        "flatflow.E001",
        "flatflow.E002",
        "flatflow.E003",
        "flatflow.E004",
        "flatflow.E005",
        "flatflow.E006",
        "flatflow.E007",
        "flatflow.E008",
        "flatflow.E009",
        "flatflow.E010",
        "flatflow.E011",
        "flatflow.W001",
    }


@pytest.mark.parametrize(
    "overrides",
    [
        {"ALLOWED_HOSTS": [".example.pl"]},
        {"ALLOWED_HOSTS": ["localhost", "flatflow.example.pl"]},
        {"SITE_URL": "https://flatflow.example.pl:8443/"},
    ],
)
def test_site_host_matches_allowed_hosts_patterns(overrides: dict[str, object]) -> None:
    with override_settings(**{**SERVER, **overrides}):
        assert ids() == set()


@override_settings(
    **SERVER,
    MAILERS={"default": {"BACKEND": "x", "OPTIONS": {"password": "CHANGE_ME"}}},
)
def test_placeholder_smtp_password_is_an_error() -> None:
    assert ids() == {"flatflow.E004"}


def test_check_deploy_runs_the_checks() -> None:
    # the pytest profile is not a server configuration: SITE_URL is http://testserver
    with pytest.raises(SystemCheckError, match=r"flatflow\.E002"):
        call_command("check", deploy=True)


def test_a_remote_database_needs_tls() -> None:
    """W002 (stage 9): psycopg's default sslmode=prefer may talk to a remote server in clear."""
    postgres = "django.db.backends.postgresql"
    remote = {"ENGINE": postgres, "HOST": "mws03.mikr.us", "OPTIONS": {}}
    assert database_without_tls(remote)
    assert not database_without_tls(remote | {"OPTIONS": {"sslmode": "require"}})
    assert not database_without_tls(remote | {"OPTIONS": {"sslmode": "verify-full"}})
    assert database_without_tls(remote | {"OPTIONS": {"sslmode": "prefer"}})
    for host in ("localhost", "127.0.0.1", "", "/var/run/postgresql"):
        assert not database_without_tls({"ENGINE": postgres, "HOST": host})
    assert not database_without_tls({"ENGINE": "django.db.backends.sqlite3", "HOST": "x"})


def test_the_session_cookie_takes_the_host_prefix_on_the_server() -> None:
    """H3 of stage 10: only on https with the Secure flag (the prefix needs both)."""
    from config.settings import session_cookie_name

    assert session_cookie_name(True, "https://mieszkownik.pl") == "__Host-sessionid"
    assert session_cookie_name(False, "https://mieszkownik.pl") == "sessionid"
    assert session_cookie_name(True, "http://localhost:40088") == "sessionid"


def test_hsts_for_subdomains_and_preload_come_from_the_env(
    db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The keys of ``.env`` reach the settings: the header is whole and Django has no W005, W021."""
    keys = {
        "SECURE_HSTS_SECONDS": "31536000",
        "SECURE_HSTS_INCLUDE_SUBDOMAINS": "True",
        "SECURE_HSTS_PRELOAD": "True",
    }
    for key, value in keys.items():
        monkeypatch.setitem(TEST_ENV, key, value)
        monkeypatch.setenv(key, value)  # the settings copy TEST_ENV there: put back afterwards
    loaded = runpy.run_path(str(settings.BASE_DIR / "config" / "settings.py"))
    with override_settings(**{key: loaded[key] for key in keys}):
        found = {message.id for message in run_checks(include_deployment_checks=True)}
        header = Client().get("/login", secure=True)["Strict-Transport-Security"]
    assert not found & {"security.W004", "security.W005", "security.W021"}
    assert header == "max-age=31536000; includeSubDomains; preload"
