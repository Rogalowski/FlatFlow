"""``seed_demo`` (B10 of stage 9): the fictional apartment behind the public screenshots."""

from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.db.models import Sum
from django.utils import timezone

from apps.apartments.models import Apartment
from apps.utilities.models import BillingPeriod
from apps.utilities.services.billing import period_total


def test_the_demo_apartment_is_complete_fictional_and_seeded_once(db: None) -> None:
    call_command("seed_demo", verbosity=0)
    apartment = Apartment.objects.get(name="Słoneczna 12")
    people = set(apartment.tenancies.values_list("user__email", flat=True))
    assert people == {"mieszko@demo.invalid", "bartek@demo.invalid", "celina@demo.invalid"}
    periods = list(apartment.billing_periods.all())
    assert len(periods) == 6
    assert {p.status for p in periods} == {BillingPeriod.Status.PUBLISHED}
    for period in periods:  # the shares add up to the bill, to the grosz
        shares = period.shares.aggregate(t=Sum("media_total"))["t"]
        assert shares == period_total(period)
    last = periods[-1].shares.order_by("tenancy__room__sort_order")
    assert [s.payment_status for s in last] == ["PAID", "PARTIAL", "UNPAID"]
    due = periods[-1].due_date
    assert due is not None and due < timezone.localdate()  # overdue on any day of the month
    assert apartment.shared_expenses.aggregate(t=Sum("amount"))["t"] == Decimal("307.70")
    assert apartment.cleaning_slots.count() == 4
    assert apartment.maintenance_items.count() == 3
    tomorrow = timezone.localdate() + timedelta(days=1)
    first = apartment.waste_pickups.filter(date=tomorrow).values_list("fraction", flat=True)
    assert list(first) == ["PAPER", "PLASTIC"]

    call_command("seed_demo", verbosity=0)
    assert Apartment.objects.filter(name="Słoneczna 12").count() == 1
