"""Login with Google (stage 16): the way there and back, whom it lets in and what it refuses."""

import base64
import hashlib
import json
import time
from collections.abc import Callable
from io import BytesIO
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlsplit
from urllib.request import Request

import pytest
from django.contrib.sessions.models import Session
from django.test import Client
from django.utils import timezone
from pytest_django import Settings

from apps.accounts.models import User
from apps.apartments.models import Room, Tenancy

JSON = "application/json"
CLIENT_ID = "123.apps.googleusercontent.com"
SECRET = "pytest-only-google-secret"


class FakeGoogle:
    """Its login page (``agree``) and its token endpoint (the ``urlopen`` of ``google.py``)."""

    def __init__(self) -> None:
        self.codes: dict[str, tuple[dict[str, str], dict[str, Any]]] = {}
        self.failure: Exception | None = None
        self.answer: bytes | None = None  # instead of a token

    def agree(self, url: str, email: str, **claims: Any) -> dict[str, str]:
        """Somebody picks the account ``email``; what Google adds to our address."""
        asked = dict(parse_qsl(urlsplit(url).query))
        code = f"4/code-{len(self.codes)}"
        token = {
            "iss": "https://accounts.google.com",
            "aud": asked["client_id"],
            "exp": int(time.time()) + 3600,
            "nonce": asked["nonce"],
            "email": email,
            "email_verified": True,
        }
        self.codes[code] = (asked, token | claims)
        return {"code": code, "state": asked["state"]}

    def __call__(self, request: Request, timeout: float) -> BytesIO:
        if self.failure:
            raise self.failure
        if self.answer is not None:
            return BytesIO(self.answer)
        assert request.full_url == "https://oauth2.googleapis.com/token"
        assert isinstance(request.data, bytes)
        form = dict(parse_qsl(request.data.decode()))
        asked, token = self.codes.pop(form["code"], ({}, {}))
        digest = hashlib.sha256(form["code_verifier"].encode()).digest()
        if not token or asked["code_challenge"] != _base64(digest):
            answer = BytesIO(b'{"error": "invalid_grant", "error_description": "Bad Request"}')
            raise HTTPError(request.full_url, 400, "Bad Request", request.headers, answer)  # type: ignore[arg-type]
        assert (form["client_id"], form["client_secret"]) == (CLIENT_ID, SECRET)
        assert form["redirect_uri"] == asked["redirect_uri"]
        id_token = f"header.{_base64(json.dumps(token).encode())}.signature"
        return BytesIO(json.dumps({"id_token": id_token}).encode())


def _base64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> FakeGoogle:
    settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET = CLIENT_ID, SECRET
    settings.ALLOW_PUBLIC_SIGNUP = True
    fake = FakeGoogle()
    monkeypatch.setattr("apps.accounts.google.urlopen", fake)
    return fake


def post(client: Client, path: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(f"/api/auth/google/{path}", body or {}, content_type=JSON)


def start(client: Client) -> str:
    url: str = post(client, "start/").json()["url"]
    return url


def come_back(client: Client, google: FakeGoogle, email: str, **claims: Any) -> Any:
    return post(client, "", google.agree(start(client), email, **claims))


def logged_in(client: Client) -> bool:
    return client.get("/api/auth/me/").status_code == 200


@pytest.fixture
def jan(make_user: Callable[..., User]) -> User:
    return make_user("jan@gmail.com", "Jan", last_login=timezone.now())


def test_google_opens_the_same_account_as_the_link(
    google: FakeGoogle, jan: User, client: Client
) -> None:
    url = start(client)
    asked = dict(parse_qsl(urlsplit(url).query))
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert asked["scope"] == "openid email"
    assert asked["redirect_uri"] == "http://testserver/auth/google"
    assert not Session.objects.exists()  # the click alone writes nothing
    cookie = client.cookies["google-login"]
    assert cookie["httponly"]
    assert cookie["samesite"] == "Lax"

    answer = post(client, "", google.agree(url, "Jan@Gmail.com"))
    assert answer.status_code == 200
    assert answer.json()["me"]["id"] == jan.pk
    assert answer.json()["new"] is None
    assert logged_in(client)
    assert client.cookies["google-login"].value == ""


def test_the_cookie_of_the_server_belongs_to_one_host(
    google: FakeGoogle, client: Client, settings: Settings
) -> None:
    settings.SESSION_COOKIE_NAME = "__Host-sessionid"
    settings.SESSION_COOKIE_SECURE = True
    start(client)
    cookie = client.cookies["__Host-google-login"]
    assert cookie["secure"]
    assert (cookie["path"], cookie["domain"]) == ("/", "")


def test_a_new_person_gives_a_name_first_and_the_ticket_works_once(
    google: FakeGoogle, client: Client, db: None
) -> None:
    answer = come_back(client, google, "ola@gmail.com").json()
    assert answer["me"] is None
    assert answer["new"]["email"] == "ola@gmail.com"
    assert not User.objects.exists()
    assert not logged_in(client)

    body = {"ticket": answer["new"]["ticket"], "display_name": "Ola", "preferred_language": "en"}
    assert post(client, "signup/", body).status_code == 200
    ola = User.objects.get()
    assert (ola.email, ola.display_name, ola.preferred_language) == ("ola@gmail.com", "Ola", "en")
    assert logged_in(client)

    stranger = Client()
    again = post(stranger, "signup/", body | {"display_name": "Ktoś"})
    assert (again.status_code, again.json()["code"]) == (400, "google_failed")
    assert not logged_in(stranger)
    ola.refresh_from_db()
    assert ola.display_name == "Ola"


def test_an_account_nobody_has_confirmed_takes_the_name_of_who_proves_the_address(
    google: FakeGoogle, client: Client, make_user: Callable[..., User]
) -> None:
    made_up = make_user("ola@gmail.com", "Ktoś obcy")
    new = come_back(client, google, "ola@gmail.com").json()["new"]
    post(client, "signup/", {"ticket": new["ticket"], "display_name": "Ola"})
    made_up.refresh_from_db()
    assert made_up.display_name == "Ola"
    assert logged_in(client)


def test_a_ticket_is_signed_for_this_purpose_only(
    google: FakeGoogle, client: Client, db: None
) -> None:
    start(client)
    for forged in ("ola@gmail.com", client.cookies["google-login"].value):
        answer = post(client, "signup/", {"ticket": forged, "display_name": "Ola"})
        assert answer.json()["code"] == "google_failed"
    assert not User.objects.exists()


def test_without_public_signup_only_existing_accounts_get_in(
    google: FakeGoogle, jan: User, client: Client, settings: Settings
) -> None:
    ticket = come_back(client, google, "ola@gmail.com").json()["new"]["ticket"]
    settings.ALLOW_PUBLIC_SIGNUP = False
    assert come_back(client, google, "ola@gmail.com").json()["code"] == "google_no_account"
    late = post(client, "signup/", {"ticket": ticket, "display_name": "Ola"})
    assert late.json()["code"] == "signup_disabled"
    assert come_back(client, google, jan.email).json()["me"]["id"] == jan.pk


@pytest.mark.parametrize(
    "claims",
    [
        {"nonce": "somebody-else"},
        {"aud": "another-app.apps.googleusercontent.com"},
        {"iss": "https://accounts.example.com"},
        {"exp": 1},
        {"exp": None},
    ],
)
def test_a_token_that_is_not_for_this_attempt_is_refused(
    google: FakeGoogle,
    jan: User,
    client: Client,
    caplog: pytest.LogCaptureFixture,
    claims: dict[str, Any],
) -> None:
    answer = come_back(client, google, jan.email, **claims)
    assert (answer.status_code, answer.json()["code"]) == (400, "google_failed")
    assert not logged_in(client)
    assert "Security: Google login refused (" in caplog.text
    assert jan.email not in caplog.text


def test_the_way_back_works_only_in_the_browser_that_started_and_once(
    google: FakeGoogle, jan: User, client: Client
) -> None:
    back = google.agree(start(client), jan.email)
    victim = Client()
    assert post(victim, "", back).json()["code"] == "google_failed"  # no attempt of its own
    start(victim)
    assert post(victim, "", back).json()["code"] == "google_failed"  # somebody else's state
    assert not logged_in(victim)

    attempt = client.cookies["google-login"].value
    assert post(client, "", back).status_code == 200
    replay = Client()
    replay.cookies["google-login"] = attempt
    assert post(replay, "", back).json()["code"] == "google_failed"  # Google: the code is used


@pytest.mark.parametrize(
    "failure",
    [URLError("refused"), TimeoutError(), HTTPError("", 500, "", {}, BytesIO(b"<html>"))],  # type: ignore[arg-type]
)
def test_google_out_of_order_is_an_ordinary_refusal(
    google: FakeGoogle, jan: User, client: Client, failure: Exception
) -> None:
    google.failure = failure
    assert come_back(client, google, jan.email).json()["code"] == "google_failed"


@pytest.mark.parametrize(
    "answer",
    [
        b"<html>",
        b"[]",
        b'{"access_token": "x"}',
        b'{"id_token": "x"}',
        b'{"id_token": "a.%%%.b"}',
        b'{"id_token": "a.W10.b"}',  # a list instead of the claims
    ],
)
def test_an_answer_that_is_not_a_token_is_an_ordinary_refusal(
    google: FakeGoogle, jan: User, client: Client, answer: bytes
) -> None:
    google.answer = answer
    assert come_back(client, google, jan.email).json()["code"] == "google_failed"


def test_an_attempt_lives_ten_minutes_and_a_ticket_fifteen(
    google: FakeGoogle, jan: User, client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = time.time()

    def later(minutes: float, path: str, body: dict[str, Any]) -> Any:
        with monkeypatch.context() as clock:
            clock.setattr(time, "time", lambda: now + minutes * 60)
            return post(client, path, body).json()

    back = google.agree(start(client), jan.email)
    assert later(11, "", back)["code"] == "google_failed"
    assert later(9, "", back)["me"]["id"] == jan.pk
    new = come_back(client, google, "ola@gmail.com").json()["new"]
    body = {"ticket": new["ticket"], "display_name": "Ola"}
    assert later(16, "signup/", body)["code"] == "google_failed"
    assert later(14, "signup/", body)["email"] == "ola@gmail.com"


@pytest.mark.parametrize(
    ("email", "claims", "code"),
    [
        ("jan@firma.pl", {"hd": "firma.pl"}, None),
        # Confirmed once, when the Google account was made: the mailbox may have a new owner
        ("jan@wp.pl", {}, "google_unconfirmed"),
        ("jan@gmail.com.example.com", {}, "google_unconfirmed"),
        ("jan@gmail.com", {"email_verified": False}, "google_unconfirmed"),
        ("jan@firma.pl", {"hd": "firma.pl", "email_verified": False}, "google_unconfirmed"),
        ("", {}, "google_unconfirmed"),
    ],
)
def test_only_an_address_google_vouches_for_logs_in(
    google: FakeGoogle,
    make_user: Callable[..., User],
    client: Client,
    email: str,
    claims: dict[str, Any],
    code: str | None,
) -> None:
    if email:
        make_user(email, "Jan", last_login=timezone.now())
    assert come_back(client, google, email, **claims).json().get("code") == code
    assert logged_in(client) == (code is None)


def test_a_person_who_has_no_account_stays_out(
    google: FakeGoogle, jan: User, client: Client
) -> None:
    """Their address is made up, so Google never gives it; were it otherwise, still no."""
    User.objects.filter(pk=jan.pk).update(has_account=False)
    assert come_back(client, google, jan.email).json()["code"] == "google_failed"
    assert not logged_in(client)


def test_a_new_session_on_a_shared_computer(
    google: FakeGoogle, jan: User, client: Client, make_user: Callable[..., User]
) -> None:
    """The session of the person before is gone, not taken over."""
    client.force_login(make_user("ola@gmail.com", "Ola", last_login=timezone.now()))
    before = client.cookies["sessionid"].value
    assert come_back(client, google, jan.email).json()["me"]["id"] == jan.pk
    assert not Session.objects.filter(session_key=before).exists()


def test_a_switched_off_account_and_a_cut_off_tenant_stay_out(
    google: FakeGoogle,
    jan: User,
    make_tenancy: Callable[..., Tenancy],
    rooms: list[Room],
    client: Client,
    settings: Settings,
) -> None:
    settings.ALLOW_PUBLIC_SIGNUP = False
    stay = make_tenancy(jan, rooms[0])
    stay.access_revoked = True
    stay.save()
    assert come_back(client, google, jan.email).json()["code"] == "access_revoked"
    stay.access_revoked = False
    stay.save()
    jan.is_active = False
    jan.save()
    assert come_back(client, google, jan.email).json()["code"] == "google_failed"
    assert not logged_in(client)


def test_without_the_keys_there_is_no_login_with_google(
    google: FakeGoogle, client: Client, settings: Settings, db: None
) -> None:
    assert client.get("/api/config/").json()["google_login"] is True
    settings.GOOGLE_CLIENT_SECRET = ""
    assert client.get("/api/config/").json()["google_login"] is False
    bodies = {
        "start/": {},
        "": {"code": "x", "state": "x"},
        "signup/": {"ticket": "x", "display_name": "Ola"},
    }
    for path, body in bodies.items():
        assert post(client, path, body).json()["code"] == "google_disabled"
        foreign = post(Client(enforce_csrf_checks=True), path, body)
        assert foreign.json()["code"] == "csrf_failed"
