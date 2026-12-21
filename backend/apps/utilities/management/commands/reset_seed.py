"""Reset database to a clean seeded test state (seed_2026 + optional seed_history)."""

import argparse
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.colors import DEFAULT_USER_COLOR
from apps.accounts.models import Language, LinkRequest, MagicLoginToken, User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.cleaning.models import (
    CleaningDutyType,
    CleaningScheduleSlot,
    CleaningSwapRequest,
    CleaningTaskAssignment,
)
from apps.expenses.models import SharedExpense
from apps.maintenance.models import MaintenanceItem
from apps.notifications.models import Notification
from apps.utilities.management.commands.seed_history import (
    SUPPORTED_YEARS,
    _resolve_target_owner,
)
from apps.utilities.models import (
    BillingPeriod,
    Meter,
    MeterReading,
    SharePayment,
    TariffComponent,
    TariffVersion,
    TenancyUtilityExclusion,
    UtilityEntry,
    UtilityParticipantShare,
    UtilityService,
)


def reset_and_seed(
    *,
    owner_email: str | None = None,
    years: list[int] | None = None,
    only_2026: bool = False,
    file_path: Path | None = None,
    force: bool = False,
    stdout: Any = None,
) -> None:
    """Wipe apartments, billing/expenses/cleaning/service data and non-superuser accounts,
    restore the owner's default profile, and re-run ``seed_2026`` (+ ``seed_history``)."""
    if not settings.DEBUG and not force:
        raise CommandError("Refusing to reset database while DEBUG=False. Pass --force to confirm.")
    if only_2026 and years:
        raise CommandError("Cannot combine --only-2026 with --year.")

    email = _resolve_target_owner(owner_email)
    owner = User.objects.filter(email=email).first()
    if owner is None:
        raise CommandError(f"Owner user {email} not found")

    cover_paths: list[str] = []
    with transaction.atomic():
        cover_paths = list(
            Apartment.objects.exclude(cover_image="").values_list("cover_image", flat=True)
        )

        # Delete child rows with PROTECT references before deleting parents.
        Notification.objects.all().delete()
        LinkRequest.objects.all().delete()
        MagicLoginToken.objects.all().delete()
        Session.objects.all().delete()

        SharePayment.objects.all().delete()
        MeterReading.objects.all().delete()
        UtilityParticipantShare.objects.all().delete()
        UtilityEntry.objects.all().delete()
        BillingPeriod.objects.all().delete()

        SharedExpense.objects.all().delete()

        CleaningSwapRequest.objects.all().delete()
        CleaningTaskAssignment.objects.all().delete()
        CleaningScheduleSlot.objects.all().delete()
        CleaningDutyType.objects.all().delete()

        TenancyUtilityExclusion.objects.all().delete()
        TariffComponent.objects.all().delete()
        TariffVersion.objects.all().delete()
        Meter.objects.all().delete()
        UtilityService.objects.all().delete()

        MaintenanceItem.objects.all().delete()

        Tenancy.objects.all().delete()
        Room.objects.all().delete()
        Apartment.objects.all().delete()

        User.objects.filter(is_superuser=False).exclude(pk=owner.pk).delete()

        owner.display_name = "Jacek"
        owner.preferred_language = Language.PL
        owner.color_hex = DEFAULT_USER_COLOR
        owner.is_active = True
        owner.save(update_fields=["display_name", "preferred_language", "color_hex", "is_active"])

        call_command("seed_2026", owner_email=email, stdout=stdout)
        if not only_2026:
            kwargs: dict[str, Any] = {"owner_email": email, "stdout": stdout}
            if years:
                kwargs["year"] = years
            if file_path is not None:
                kwargs["file"] = file_path
            call_command("seed_history", **kwargs)

    for path in cover_paths:
        if path and default_storage.exists(path):
            default_storage.delete(path)


class Command(BaseCommand):
    help = "Wipe test/live changes and restore the clean seed_2026 (+ seed_history) state."

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--owner-email", type=str, default=None)
        parser.add_argument(
            "--only-2026",
            action="store_true",
            help="Seed only 2026 after resetting (skip 2024-2025 history).",
        )
        parser.add_argument(
            "--year",
            action="append",
            type=int,
            choices=SUPPORTED_YEARS,
            help="Historical year(s) to seed after reset (default: 2024 and 2025).",
        )
        parser.add_argument(
            "--file",
            type=Path,
            default=None,
            help="Optional Excel workbook override for historical years.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Allow resetting even when DEBUG=False.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        reset_and_seed(
            owner_email=options["owner_email"],
            years=options["year"],
            only_2026=options["only_2026"],
            file_path=options["file"],
            force=options["force"],
            stdout=self.stdout,
        )
        self.stdout.write(self.style.SUCCESS("Database reset to clean seeded state."))
