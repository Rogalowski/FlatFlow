"""What leaves a published period: notifications and the chart data."""

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from django.core import mail
from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.notifications.models import Notification
from apps.utilities.models import TariffVersion
from apps.utilities.tests.test_billing import (
    add_entry,
    gas_reading,
    media,
    new_period,
    post,
    publish,
)

__all__ = ["media"]
JSON = "application/json"
IBAN = "PL61109010140000071219812874"


@pytest.fixture
def tenant(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> User:
    Apartment.objects.filter(pk=apartment.pk).update(
        bank_account_iban=IBAN, bank_recipient_name="Jacek R."
    )
    make_tenancy(owner, rooms[0])
    ola = make_user("ola@example.com", "Ola", language="en")
    make_tenancy(ola, rooms[1])
    return ola


def published(
    client: Client, apartment: Apartment, media: SimpleNamespace, month: int, **body: Any
) -> dict[str, Any]:
    period = new_period(client, apartment, month=month)
    add_entry(client, apartment, period, utility_service_id=media.internet.pk)
    return dict(publish(client, apartment, period, **body).json())


def test_publication_and_correction_are_mailed_in_the_tenants_language(
    apartment: Apartment,
    owner: User,
    tenant: User,
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> None:
    client = api(owner)
    period = published(client, apartment, media, 1)
    notices = Notification.objects.filter(recipient=tenant)
    assert [(n.event_type, n.title, n.email_sent) for n in notices] == [
        ("BILL_PUBLISHED", "Bill 01/2026: 30.00 PLN to pay", True)
    ]
    # The owner published it himself: he is not told about his own bill
    assert not Notification.objects.filter(recipient=owner).exists()

    post(client, f"/api/apartments/{apartment.pk}/billing-periods/{period['id']}/reopen/")
    mail.outbox.clear()
    publish(client, apartment, period)
    latest = Notification.objects.filter(recipient=tenant).values_list("event_type", flat=True)
    assert latest[0] == "BILL_CORRECTED"
    assert [m.to for m in mail.outbox] == [["ola@example.com"]]

    post(client, f"/api/apartments/{apartment.pk}/billing-periods/{period['id']}/reopen/")
    mail.outbox.clear()
    publish(client, apartment, period, notify=False)
    assert mail.outbox == []


def test_a_new_tariff_version_and_a_payment_are_announced_in_app(
    apartment: Apartment,
    owner: User,
    tenant: User,
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> None:
    client = api(owner)
    published(client, apartment, media, 1)
    old = TariffVersion.objects.get(utility_service=media.internet)
    clone = post(
        client,
        f"/api/apartments/{apartment.pk}/tariffs/{old.pk}/clone/",
        {"valid_from": "2026-02-01", "name": "Internet 1 Gb/s"},
    )
    assert clone.status_code == 201
    february = published(client, apartment, media, 2)
    published(client, apartment, media, 3)  # the tariff is no longer new
    changed = Notification.objects.filter(recipient=tenant, event_type="TARIFF_CHANGED")
    assert [(n.title, n.email_sent) for n in changed] == [("New tariff: Internet 1 Gb/s", False)]

    share = next(s for s in february["shares"] if s["display_name"] == "Ola")
    post(
        client, f"/api/shares/{share['id']}/payments/", {"amount": "30.00", "paid_at": "2026-03-05"}
    )
    paid = Notification.objects.get(recipient=tenant, event_type="PAYMENT_RECORDED")
    assert (paid.title, paid.body, paid.email_sent) == (
        "Payment of 30.00 PLN recorded",
        "Bill 02/2026: paid in full.",
        False,
    )


def test_chart_data_per_utility_and_month(
    apartment: Apartment,
    owner: User,
    tenant: User,
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> None:
    client = api(owner)
    for month, after in ((1, "110"), (2, "125")):
        period = new_period(client, apartment, month=month)
        add_entry(
            client, apartment, period, **gas_reading(media, after, "100" if month == 1 else None)
        )
        publish(client, apartment, period)
    new_period(client, apartment, month=3)  # a draft is not in the charts
    series = (
        api(tenant).get(f"/api/apartments/{apartment.pk}/analytics/utilities/?years=2026").json()
    )
    assert [
        (s["code"], [(p["month"], p["usage"], p["cost"]) for p in s["points"]]) for s in series
    ] == [("GAS", [(1, "10.000", "40.00"), (2, "15.000", "45.00")])]
    assert (
        client.get(f"/api/apartments/{apartment.pk}/analytics/utilities/?years=x").status_code
        == 422
    )
