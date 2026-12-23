"""The session of the API: Django's, with Ninja's CSRF check."""

from typing import Any

from django.http import HttpRequest
from ninja.security import SessionAuth

from apps.accounts.models import User
from apps.demo.services import spend

SAFE = ("GET", "HEAD", "OPTIONS")


class AccountAuth(SessionAuth):
    """In the demo (stage 14) anybody has a session: every change and every PDF of a copy counts."""

    def authenticate(self, request: HttpRequest, key: str | None) -> Any:
        user = super().authenticate(request, key)
        counts = request.method not in SAFE or request.path.endswith("pdf/")  # also export-pdf/
        if counts and isinstance(user, User) and user.demo_id is not None:
            spend(user.demo_id)
        return user
