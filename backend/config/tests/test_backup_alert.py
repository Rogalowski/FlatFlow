from collections.abc import Callable

import pytest
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.accounts.models import User


def test_alert_goes_to_active_superusers_in_their_language(
    make_user: Callable[..., User],
) -> None:
    make_user("jacek@example.com", "Jacek", is_staff=True, is_superuser=True)
    make_user("admin@example.com", "O'Neil", language="en", is_staff=True, is_superuser=True)
    make_user("old@example.com", is_superuser=True, is_active=False)
    make_user("kamil@example.com")

    call_command("backup_alert")

    sent = {message.to[0]: message for message in mail.outbox}
    assert sorted(sent) == ["admin@example.com", "jacek@example.com"]
    assert sent["jacek@example.com"].subject == "Mieszkownik: kopia bazy danych nie powiodła się"
    assert sent["admin@example.com"].subject == "Mieszkownik: the database backup failed"
    assert sent["admin@example.com"].body.startswith("Hi O'Neil,")
    assert "journalctl --user -u 'flatflow-*-backup'" in sent["jacek@example.com"].body


def test_alert_reads_only_columns_of_the_first_migration(
    make_user: Callable[..., User],
) -> None:
    """deploy.sh may run it with new code on the old schema (a failed backup before migrate)."""
    make_user("jacek@example.com", "Jacek", is_staff=True, is_superuser=True)
    with CaptureQueriesContext(connection) as queries:
        call_command("backup_alert")
    users = [q["sql"] for q in queries if 'FROM "accounts_user"' in q["sql"]]
    assert users
    for column in ("last_name", "phone", "removed_at", "color_hex"):
        assert all(column not in sql for sql in users)


def test_alert_without_a_superuser_fails(make_user: Callable[..., User]) -> None:
    make_user("kamil@example.com", is_staff=True)
    with pytest.raises(CommandError, match="No active superuser"):
        call_command("backup_alert")
    assert mail.outbox == []
