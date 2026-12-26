"""Passwordless accounts, Magic Link tokens and the log of link requests behind the rate limit."""

from typing import Any

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models

from apps.accounts.colors import (
    DEFAULT_USER_COLOR,
    global_color_counts,
    pick_free_color,
)


class Language(models.TextChoices):
    PL = "pl", "Polski"
    EN = "en", "English"


class UserManager(BaseUserManager["User"]):
    """Creates users without a usable password: they log in with a Magic Link."""

    def create_user(self, email: str, **fields: Any) -> User:
        if not fields.get("color_hex"):
            counts = global_color_counts()
            fields["color_hex"] = pick_free_color(counts.keys(), counts)
        else:
            fields["color_hex"] = str(fields["color_hex"]).upper()
        user = self.model(email=email.strip().lower(), **fields)
        user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **fields: Any) -> User:
        """Used by ``createsuperuser --noinput``; any password is ignored."""
        return self.create_user(email, is_staff=True, is_superuser=True, **fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Account identified by e-mail; ``preferred_language`` drives the UI, mails and PDFs.

    The password field only carries the session hash: replacing it with a new unusable value
    (``apps.accounts.services.end_sessions``) logs the user out everywhere.
    """

    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=100)
    # Private (the owner and the person themselves): required in new forms, blank for older
    # accounts (K7, K9 of stage 7)
    last_name = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=16, blank=True)
    preferred_language = models.CharField(
        max_length=2, choices=Language.choices, default=Language.PL
    )
    color_hex = models.CharField(max_length=7, default=DEFAULT_USER_COLOR)
    theme_from_color = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    # False: a person added by name only (a child in a family, D5 of stage 13). The e-mail is
    # then a placeholder; nobody can log in until a real one is added
    has_account = models.BooleanField(default=True)
    # The address an owner typed in for a person who has not accepted the invitation yet (then
    # ``has_account`` is False). Until the link from the mail is opened nothing joins this person
    # with the account that may have this address (``joining.py``)
    invited_email = models.EmailField(blank=True, db_index=True)
    # A person of a visitor's copy of the public demo (stage 14): goes away with the copy, never
    # logs in with a link and gets no mail
    demo = models.ForeignKey(
        "demo.DemoCopy",
        null=True,
        blank=True,
        editable=False,
        on_delete=models.PROTECT,
        related_name="people",
    )
    # Set when the person deleted the account (K6 of stage 7): only the first name stays
    removed_at = models.DateTimeField(null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["display_name"]

    def __str__(self) -> str:
        return self.email

    @property
    def mail_address(self) -> str:
        """Where a link for this person goes: the own address, or the one they are invited to."""
        return self.email if self.has_account else self.invited_email

    def clean(self) -> None:
        super().clean()
        self.email = self.email.strip().lower()  # as the API stores it (admin forms)
        self.color_hex = (self.color_hex or DEFAULT_USER_COLOR).strip().upper()


class MagicLoginToken(models.Model):
    """One-time login or invitation link. Only the SHA-256 of the raw token is stored.

    The same mail may carry a code (F1-F3 of stage 15) for the app installed on a phone, where the
    link opens in the browser instead. The code works only with the secret of the page that asked
    for the mail (``challenge``), and is stored as the SHA-256 of both together."""

    class Purpose(models.TextChoices):
        LOGIN = "LOGIN"
        INVITE = "INVITE"
        DELETE = "DELETE"  # confirms deleting the account (K6 of stage 7), never logs in
        # Codes only, no link; each approves one thing (``services.send_approval_code``)
        PAYEE = "PAYEE"  # new payment details (``apartments.payments``)
        OFFER = "OFFER"  # offering the apartment to another owner

    token_hash = models.CharField(max_length=64, unique=True)
    # Where the link went. It proves only that this mailbox is somebody's: when the user has
    # another address by now, the link is worth nothing (nor is one from before this field)
    address = models.EmailField(blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="magic_tokens")
    purpose = models.CharField(max_length=6, choices=Purpose.choices)
    apartment = models.ForeignKey(
        "apartments.Apartment", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    challenge_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)
    code_hash = models.CharField(max_length=64, blank=True, default="")
    code_tries = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.purpose} for user {self.user_id}"


class InvitationSent(models.Model):
    """An invitation mailed for an owner; the daily limit counts recent rows. Not the tokens: they
    go away with a deleted apartment."""

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"by user {self.owner_id} at {self.created_at}"


class LinkRequest(models.Model):
    """An accepted link request (request-link or signup); the rate limit counts recent rows."""

    email_hash = models.CharField(max_length=64, db_index=True)
    ip = models.CharField(max_length=45, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self) -> str:
        return f"{self.ip} at {self.created_at}"
