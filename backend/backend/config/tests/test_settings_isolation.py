import re
import runpy
from pathlib import Path

from django.conf import settings

from config.test_profile import DB_KEYS, TEST_ENV

BACKEND = Path(__file__).resolve().parents[2]
SETTINGS_SOURCE = (BACKEND / "config" / "settings.py").read_text(encoding="utf-8")
ENV_KEYS = set(re.findall(r'env(?:\.\w+)?\(\s*"([A-Z0-9_]+)"', SETTINGS_SOURCE))


def test_every_env_key_has_a_test_value() -> None:
    assert ENV_KEYS, "no env() keys found: the pattern no longer matches settings.py"
    assert ENV_KEYS - DB_KEYS - TEST_ENV.keys() == set()


def test_test_profile_has_no_stale_keys() -> None:
    assert TEST_ENV.keys() <= ENV_KEYS


def test_env_template_has_exactly_the_settings_keys_and_is_ascii() -> None:
    template = runpy.run_path(str(BACKEND / "scripts" / "init_dev_env.py"))["TEMPLATE"]
    assert set(re.findall(r"^([A-Z0-9_]+)=", template, re.MULTILINE)) == ENV_KEYS
    template.encode("ascii")


def test_profile_replaces_dotenv_values() -> None:
    assert TEST_ENV["SECRET_KEY"] == settings.SECRET_KEY
    assert TEST_ENV["SITE_URL"] == settings.SITE_URL
    assert settings.ALLOW_PUBLIC_SIGNUP is False
