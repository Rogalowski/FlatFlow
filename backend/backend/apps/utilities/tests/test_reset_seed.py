from datetime import date
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from pytest_django import Settings

from apps.accounts.colors import DEFAULT_USER_COLOR, USER_COLOR_PALETTE
from apps.accounts.models import Language, MagicLoginToken, User
from apps.apartments.models import Apartment
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningSwapRequest
from apps.expenses.models import SharedExpense
from apps.notifications.models import Notification
from apps.utilities.management.commands.seed_2026 import APARTMENT
from apps.utilities.models import BillingPeriod
from apps.utilities.schemas import EntryIn, PeriodIn
from apps.utilities.services import billing


@pytest.mark.django_db
def test_reset_seed_requires_force_when_debug_false(settings: Settings) -> None:
    settings.DEBUG = False
    User.objects.create_superuser(email="owner@example.com", display_name="Jacek")

    with pytest.raises(CommandError, match="--force"):
        call_command("reset_seed")

    with pytest.raises(CommandError, match="--force"):
        call_command("seed_history", reset=True)


@pytest.mark.django_db
def test_reset_seed_clears_test_changes_and_restores_seed(settings: Settings) -> None:
    settings.DEBUG = True
    owner = User.objects.create_superuser(email="owner@example.com", display_name="Jacek")
    call_command("seed_history")

    # Simulate manual testing changes: edited owner profile, extra apartment, test user,
    # extra Dec 2026 billing period, purchase, notification, swap request and login token.
    owner.display_name = "Jacek Testowy"
    owner.preferred_language = Language.EN
    owner.color_hex = USER_COLOR_PALETTE[15]
    owner.save()

    tester = User.objects.create_user(email="tester@example.com", display_name="Tester")
    Apartment.objects.create(owner=owner, name="Drugie testowe")
    MagicLoginToken.objects.create(
        token_hash="a" * 64,
        user=tester,
        purpose=MagicLoginToken.Purpose.LOGIN,
        expires_at="2099-01-01T00:00:00Z",
    )
    Notification.objects.create(
        recipient=owner,
        event_type=Notification.Event.BILL_PUBLISHED,
        title="Test",
        body="Body",
    )

    na_krzywka = Apartment.objects.get(name=APARTMENT)
    dec26 = billing.create_period(na_krzywka, PeriodIn(year=2026, month=12))
    trash = na_krzywka.utility_services.get(code="TRASH")
    billing.add_entry(dec26, EntryIn(utility_service_id=trash.pk))
    SharedExpense.objects.create(
        apartment=na_krzywka,
        paid_by=owner,
        created_by=owner,
        expense_date=date(2026, 12, 10),
        billing_year=2026,
        amount=Decimal("99.00"),
        description="Test purchase",
    )
    slot = CleaningScheduleSlot.objects.filter(apartment=na_krzywka).first()
    assert slot is not None
    duty = CleaningDutyType.objects.filter(apartment=na_krzywka).first()
    assert duty is not None
    assignment = slot.assignments.first()
    if assignment is not None:
        CleaningSwapRequest.objects.create(
            apartment=na_krzywka,
            requester=owner,
            target_user=tester,
            source_assignment=assignment,
        )

    call_command("reset_seed")

    owner.refresh_from_db()
    assert (owner.display_name, owner.preferred_language, owner.color_hex) == (
        "Jacek",
        Language.PL,
        DEFAULT_USER_COLOR,
    )
    assert Apartment.objects.count() == 1
    assert Apartment.objects.get().name == APARTMENT
    assert User.objects.count() == 9
    assert not User.objects.filter(email="tester@example.com").exists()
    assert BillingPeriod.objects.count() == 34
    assert not BillingPeriod.objects.filter(year=2026, month=12).exists()
    assert SharedExpense.objects.count() == 45
    assert CleaningScheduleSlot.objects.count() == 152
    assert Notification.objects.count() == 0
    assert MagicLoginToken.objects.count() == 0
    assert CleaningSwapRequest.objects.count() == 0


@pytest.mark.django_db
def test_reset_seed_only_2026_and_seed_history_reset_alias(settings: Settings) -> None:
    settings.DEBUG = False
    User.objects.create_superuser(email="owner@example.com", display_name="Jacek")
    call_command("seed_history")

    call_command("reset_seed", only_2026=True, force=True)
    assert BillingPeriod.objects.count() == 11
    assert SharedExpense.objects.count() == 4
    assert CleaningScheduleSlot.objects.count() == 48

    call_command("seed_history", reset=True, year=[2025], force=True)
    assert BillingPeriod.objects.filter(year=2024).count() == 0
    assert BillingPeriod.objects.filter(year=2025).count() == 12
    assert BillingPeriod.objects.filter(year=2026).count() == 11
