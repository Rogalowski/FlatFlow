import io
import re
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from django.core import mail
from django.core.mail import EmailMessage
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from pytest_django import Settings

from apps.accounts.models import LinkRequest, MagicLoginToken, User
from apps.accounts.services import sha256

JSON = "application/json"
PERSON = {"last_name": "Nowak", "phone": "+48 600 100 200"}


def request_link(client: Client, email: str, **extra: Any) -> Any:
    return client.post("/api/auth/request-link/", {"email": email}, content_type=JSON, **extra)


def verify(client: Client, token: str) -> Any:
    return client.post("/api/auth/verify-token/", {"token": token}, content_type=JSON)


def token_from(message: EmailMessage) -> str:
    match = re.search(r"/auth/magic\?token=([\w-]+)", str(message.body))
    assert match, message.body
    return match.group(1)


def test_login_link_is_mailed_hashed_and_single_use(owner: User, client: Client) -> None:
    response = request_link(client, " JACEK@Example.com ")

    assert response.status_code == 204
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == [owner.email]
    assert message.subject == "Mieszkownik: link do logowania"
    raw = token_from(message)
    assert "http://testserver/auth/magic?token=" in str(message.body)
    stored = MagicLoginToken.objects.get()
    assert stored.token_hash == sha256(raw)
    assert stored.purpose == MagicLoginToken.Purpose.LOGIN
    assert timedelta(minutes=14) < stored.expires_at - timezone.now() <= timedelta(minutes=15)

    response = verify(client, raw)
    assert response.status_code == 200
    assert response.json()["email"] == owner.email
    assert client.get("/api/auth/me/").status_code == 200

    again = verify(Client(), raw)
    assert again.status_code == 400
    assert again.json()["code"] == "invalid_token"


def test_mail_is_in_the_users_language(make_user: Callable[..., User], client: Client) -> None:
    ann = make_user("ann@example.com", "Ann", language="en")
    request_link(client, "ann@example.com")
    assert mail.outbox[0].subject == "Mieszkownik: your login link"
    # Before the first login the name may be anybody's text sent to a stranger through our server
    assert "Ann" not in str(mail.outbox[0].body)
    User.objects.filter(pk=ann.pk).update(last_login=timezone.now())
    request_link(client, "ann@example.com")
    assert "Hi Ann," in str(mail.outbox[1].body)


def test_link_is_logged_plainly_only_with_debug(
    owner: User, client: Client, settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    request_link(client, owner.email)
    assert "auth/magic?token=" not in caplog.text

    settings.DEBUG = True
    request_link(client, owner.email)
    assert f"auth/magic?token={token_from(mail.outbox[-1])}" in caplog.text


def test_expired_token_is_rejected(owner: User, client: Client) -> None:
    request_link(client, owner.email)
    MagicLoginToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    response = verify(client, token_from(mail.outbox[0]))
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_token"


def test_unknown_token_is_rejected(db: None, client: Client) -> None:
    assert verify(client, "no-such-token").json()["code"] == "invalid_token"


def test_unknown_email_gets_the_same_answer_and_no_mail(db: None, client: Client) -> None:
    response = request_link(client, "nobody@example.com")
    assert response.status_code == 204
    assert mail.outbox == []
    assert not MagicLoginToken.objects.exists()


def test_development_returns_the_link_for_the_login_page(
    owner: User, make_user: Callable[..., User], client: Client, settings: Settings
) -> None:
    settings.MAGIC_LINK_IN_RESPONSE = True
    response = request_link(client, owner.email)
    assert response.status_code == 200
    link = response.json()["link"]
    assert link == f"http://testserver/auth/magic?token={token_from(mail.outbox[0])}"
    assert verify(client, link.split("token=")[1]).status_code == 200
    # no link (and no mail) for accounts that do not exist or may not log in, and the limit first
    mail.outbox.clear()
    assert request_link(Client(), "nobody@example.com").json() == {"link": None}
    make_user("gone@example.com", is_active=False)
    assert request_link(Client(), "gone@example.com").json() == {"link": None}
    assert mail.outbox == []
    for _ in range(2):
        assert request_link(Client(), owner.email).status_code == 200
    assert request_link(Client(), owner.email).status_code == 429


def test_invalid_email_is_a_validation_error(db: None, client: Client) -> None:
    response = request_link(client, "not-an-email")
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_rate_limit_three_per_email_in_ten_minutes(owner: User, client: Client) -> None:
    for _ in range(3):
        assert request_link(client, owner.email).status_code == 204

    response = request_link(client, owner.email)
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert len(mail.outbox) == 3

    LinkRequest.objects.update(created_at=timezone.now() - timedelta(minutes=11))
    assert request_link(client, owner.email).status_code == 204


def test_rate_limit_ten_per_ip(db: None, client: Client) -> None:
    for i in range(10):
        assert (
            request_link(client, f"user{i}@example.com", REMOTE_ADDR="10.0.0.1").status_code == 204
        )

    assert request_link(client, "user10@example.com", REMOTE_ADDR="10.0.0.1").status_code == 429
    assert request_link(client, "user10@example.com", REMOTE_ADDR="10.0.0.2").status_code == 204


def test_client_ip_behind_a_proxy(db: None, client: Client, settings: Settings) -> None:
    settings.NUM_PROXIES = 1
    request_link(client, "a@example.com", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.7")
    assert LinkRequest.objects.get().ip == "203.0.113.7"
    # Past the proxy anyone may send anything as the header: not an error, not a new address
    for header in ("x" * 5000, "nobody", "fe80::1%" + "x" * 90):
        LinkRequest.objects.all().delete()
        sent = request_link(client, "a@example.com", HTTP_X_FORWARDED_FOR=header)
        assert sent.status_code == 204
        assert LinkRequest.objects.get().ip in ("127.0.0.1", "fe80::1")


def test_public_endpoints_require_csrf(owner: User) -> None:
    client = Client(enforce_csrf_checks=True)
    signup = {
        "email": "new@example.com",
        "display_name": "New",
        "last_name": "Nowak",
        "phone": "+48600100200",
    }
    for path, body in (
        ("/api/auth/request-link/", {"email": owner.email}),
        ("/api/auth/verify-token/", {"token": "x"}),
        ("/api/auth/verify-code/", {"challenge": "x" * 36, "code": "12345678"}),
        ("/api/auth/signup/", signup),
    ):
        response = client.post(path, body, content_type=JSON)
        assert response.status_code == 403, path
        assert response.json()["code"] == "csrf_failed"

    assert client.get("/api/config/").status_code == 200
    token = client.cookies["csrftoken"].value
    assert request_link(client, owner.email, HTTP_X_CSRFTOKEN=token).status_code == 204


def test_session_endpoints_require_csrf(owner: User, caplog: pytest.LogCaptureFixture) -> None:
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    response = client.patch("/api/auth/me/", {"preferred_language": "en"}, content_type=JSON)
    assert response.status_code == 403
    assert response.json()["code"] == "csrf_failed"
    # A security event in the log also without DEBUG (stage 9 review)
    assert "Forbidden (CSRF" in caplog.text


def test_signup_is_disabled_by_default(db: None, client: Client) -> None:
    payload = {"email": "new@example.com", "display_name": "New"} | PERSON
    response = client.post("/api/auth/signup/", payload, content_type=JSON)
    assert response.status_code == 403
    assert response.json()["code"] == "signup_disabled"
    assert not User.objects.exists()


def test_signup_when_enabled(db: None, client: Client, settings: Settings) -> None:
    settings.ALLOW_PUBLIC_SIGNUP = True
    payload = {
        "email": "New@Example.com",
        "display_name": "New",
        "preferred_language": "en",
    }

    assert client.post("/api/auth/signup/", payload, content_type=JSON).status_code == 204
    user = User.objects.get()
    assert (user.email, user.display_name, user.preferred_language) == (
        "new@example.com",
        "New",
        "en",
    )
    assert (user.last_name, user.phone, user.has_account) == ("", "", True)
    assert not user.has_usable_password()
    assert mail.outbox[0].subject == "Mieszkownik: your login link"

    # An existing address gets a login link, not an error (no account enumeration)
    User.objects.update(last_login=timezone.now())
    payload["display_name"] = "Other"
    assert client.post("/api/auth/signup/", payload, content_type=JSON).status_code == 204
    assert User.objects.get().display_name == "New"
    assert len(mail.outbox) == 2


def test_signup_never_fills_an_existing_account(
    make_user: Callable[..., User], client: Client, settings: Settings
) -> None:
    """Whoever types an address does not prove it is his: the account stays as it is, also when
    the request carries more than the form asks for."""
    settings.ALLOW_PUBLIC_SIGNUP = True
    kamil = make_user("kamil@example.com", "Kamil", last_login=timezone.now())
    payload = {"email": "kamil@example.com", "display_name": "X"} | PERSON
    assert client.post("/api/auth/signup/", payload, content_type=JSON).status_code == 204
    kamil.refresh_from_db()
    assert (kamil.display_name, kamil.last_name, kamil.phone) == ("Kamil", "", "")
    assert len(mail.outbox) == 1  # the login link goes to the real owner of the address


def test_me_and_language_change(owner: User, api: Callable[[User], Client]) -> None:
    client = api(owner)
    me = client.get("/api/auth/me/").json()
    assert me["preferred_language"] == "pl"
    assert me["apartments"] == []

    response = client.patch("/api/auth/me/", {"preferred_language": "en"}, content_type=JSON)
    assert response.status_code == 200
    assert response.json()["preferred_language"] == "en"

    for bad in ({"preferred_language": "de"}, {"display_name": None}, {"display_name": " "}):
        assert client.patch("/api/auth/me/", bad, content_type=JSON).status_code == 422


def test_the_own_profile_has_the_last_name_and_phone(
    owner: User, api: Callable[[User], Client]
) -> None:
    client = api(owner)
    assert (client.get("/api/auth/me/").json()["last_name"], owner.phone) == ("", "")
    changed = client.patch(
        "/api/auth/me/", {"last_name": "Kowalski", "phone": "0048 501 234 567"}, content_type=JSON
    ).json()
    assert (changed["last_name"], changed["phone"]) == ("Kowalski", "+48501234567")
    assert client.patch("/api/auth/me/", {"phone": "+0"}, content_type=JSON).status_code == 422


def test_logout_ends_the_session(owner: User, api: Callable[[User], Client]) -> None:
    client = api(owner)
    assert client.post("/api/auth/logout/").status_code == 204
    response = client.get("/api/auth/me/")
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


@pytest.mark.parametrize("path", ["/api/auth/me/", "/api/apartments/"])
def test_login_required(db: None, client: Client, path: str) -> None:
    assert client.get(path).status_code == 401


def test_public_config(db: None, client: Client) -> None:
    config = client.get("/api/config/").json()
    assert config == {
        "app_name": "Mieszkownik",
        "allow_public_signup": False,
        "allow_demo": False,
        "google_login": False,
        "turnstile_site_key": "",
        "languages": ["pl", "en"],
        "donate_url": "",
        "contact_email": "kontakt@example.com",
    }


def test_prune_auth_forgets_old_requests_and_tokens(owner: User, client: Client) -> None:
    """Stage 9 (privacy policy): link requests live for the rate-limit window, tokens a day
    after they expired or were used."""
    request_link(client, owner.email)
    old = timezone.now() - timedelta(days=2)
    LinkRequest.objects.update(created_at=old)
    MagicLoginToken.objects.update(expires_at=old)
    fresh = MagicLoginToken.objects.create(
        token_hash=sha256("fresh"),
        user=owner,
        purpose=MagicLoginToken.Purpose.LOGIN,
        expires_at=timezone.now() + timedelta(minutes=15),
    )
    call_command("prune_auth", stdout=io.StringIO())
    assert not LinkRequest.objects.exists()
    assert list(MagicLoginToken.objects.all()) == [fresh]


# --- The code in the same mail (stage 15): an installed app, where the link opens elsewhere ------

CHALLENGE = "5b1f0c9e-7a34-4d0c-9d5e-2f6f0c1b7a11"


def request_code(client: Client, email: str, challenge: str = CHALLENGE) -> Any:
    body = {"email": email, "challenge": challenge}
    return client.post("/api/auth/request-link/", body, content_type=JSON)


def verify_code(client: Client, code: str, challenge: str = CHALLENGE) -> Any:
    body = {"challenge": challenge, "code": code}
    return client.post("/api/auth/verify-code/", body, content_type=JSON)


def code_from(message: EmailMessage) -> str:
    match = re.search(r"^(\d{4}) (\d{4})$", str(message.body), re.MULTILINE)
    assert match, message.body
    return "".join(match.groups())


def another(code: str) -> str:
    return f"{(int(code) + 1) % 10**8:08}"


def test_the_code_logs_in_once_and_is_stored_hashed(owner: User, client: Client) -> None:
    assert request_code(client, owner.email).status_code == 204
    message = mail.outbox[0]
    code = code_from(message)
    assert "Nie podawaj go nikomu." in str(message.body)
    stored = MagicLoginToken.objects.get()
    assert stored.challenge_hash == sha256(CHALLENGE)
    assert stored.code_hash == sha256(f"{CHALLENGE}:{code}")

    response = verify_code(client, code)
    assert response.status_code == 200
    assert response.json()["email"] == owner.email
    assert client.get("/api/auth/me/").status_code == 200
    # One mail, one login: neither the code nor the link works again
    assert verify_code(Client(), code).json()["code"] == "invalid_code"
    assert verify(Client(), token_from(message)).json()["code"] == "invalid_token"


def test_no_code_after_the_link_nor_without_a_page_that_takes_one(
    owner: User, client: Client
) -> None:
    request_link(client, owner.email)
    assert not re.search(r"^\d{4} \d{4}$", str(mail.outbox[0].body), re.MULTILINE)
    assert "kod" not in str(mail.outbox[0].body)
    request_code(client, owner.email)
    assert verify(client, token_from(mail.outbox[1])).status_code == 200
    assert verify_code(Client(), code_from(mail.outbox[1])).status_code == 400


def test_five_wrong_codes_and_only_the_link_works(
    owner: User, client: Client, caplog: pytest.LogCaptureFixture
) -> None:
    request_code(client, owner.email)
    code = code_from(mail.outbox[0])
    for _ in range(5):
        answer = verify_code(client, another(code))
        assert (answer.status_code, answer.json()["code"]) == (400, "invalid_code")
    assert f"Security: wrong login code for user {owner.pk}" in caplog.text
    assert code not in caplog.text
    assert verify_code(client, code).json()["code"] == "invalid_code"
    assert verify(client, token_from(mail.outbox[0])).status_code == 200


def test_the_fifth_try_may_still_be_right(owner: User, client: Client) -> None:
    request_code(client, owner.email)
    code = code_from(mail.outbox[0])
    for _ in range(4):
        verify_code(client, another(code))
    assert verify_code(client, code).status_code == 200


def test_the_code_belongs_to_the_page_that_asked_for_it(owner: User, client: Client) -> None:
    """Somebody who asks for the same address has a mail and tries of his own: he can neither use
    the code of another page nor use up its tries."""
    request_code(client, owner.email)
    other = "another-page-" + "x" * 30
    request_code(Client(), owner.email, other)
    mine, theirs = code_from(mail.outbox[0]), code_from(mail.outbox[1])
    assert verify_code(Client(), mine, other).status_code == 400
    for _ in range(5):
        verify_code(Client(), another(theirs), other)
    assert verify_code(client, mine).status_code == 200


def test_the_answer_does_not_tell_whether_an_account_exists(
    owner: User, make_user: Callable[..., User], client: Client
) -> None:
    make_user("gone@example.com", is_active=False)
    request_code(client, owner.email)
    known = verify_code(client, another(code_from(mail.outbox[0])))
    for email in ("nobody@example.com", "gone@example.com"):
        challenge = email.ljust(40, "x")
        assert request_code(client, email, challenge).status_code == 204
        unknown = verify_code(client, "12345678", challenge)
        assert (unknown.status_code, unknown.json()) == (known.status_code, known.json())
    assert len(mail.outbox) == 1


def test_an_old_code_is_refused(owner: User, client: Client) -> None:
    request_code(client, owner.email)
    MagicLoginToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert verify_code(client, code_from(mail.outbox[0])).status_code == 400


def test_no_code_for_somebody_who_may_not_log_in_any_more(owner: User, client: Client) -> None:
    request_code(client, owner.email)
    User.objects.update(is_active=False)
    assert verify_code(client, code_from(mail.outbox[0])).json()["code"] == "invalid_code"


def test_the_shape_of_a_code_and_of_a_challenge(owner: User, client: Client) -> None:
    for code in ("1234567", "123456789", "1234 5678", "abcdefgh", "١٢٣٤٥٦٧٨"):
        assert verify_code(client, code).status_code == 422, code
    assert request_code(client, owner.email, "short").status_code == 422
    assert mail.outbox == []


def test_a_new_account_gets_a_code_too(db: None, client: Client, settings: Settings) -> None:
    settings.ALLOW_PUBLIC_SIGNUP = True
    body = {"email": "new@example.com", "display_name": "New", "preferred_language": "en"}
    body["challenge"] = CHALLENGE
    assert client.post("/api/auth/signup/", body, content_type=JSON).status_code == 204
    assert "Never give it to anyone." in str(mail.outbox[0].body)
    assert verify_code(client, code_from(mail.outbox[0])).json()["display_name"] == "New"
