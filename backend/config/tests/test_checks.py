import pytest
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.test import override_settings

from config.checks import check_server_settings

SERVER = {
    "DEBUG": False,
    "MAGIC_LINK_IN_RESPONSE": False,
    "NUM_PROXIES": 1,
    "SITE_URL": "https://flatflow.example.pl",
    "ALLOWED_HOSTS": ["flatflow.example.pl"],
    "SECRET_KEY": "s" * 50,
    "DEFAULT_FROM_EMAIL": "FlatFlow <noreply@flatflow.example.pl>",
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
        "DEFAULT_FROM_EMAIL": "FlatFlow <noreply@localhost>",
        "ALLOW_PUBLIC_SIGNUP": True,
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
