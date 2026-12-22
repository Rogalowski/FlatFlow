from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal as D
from types import SimpleNamespace
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.utilities.models import Meter, TariffVersion, UtilityService
from apps.utilities.services.billing import overdue_shares

JSON = "application/json"


@pytest.fixture
def media(apartment: Apartment) -> SimpleNamespace:
    """Gas (meter; 1 zł/m3 + 30 zł/month, by room weight), trash (10.80 per person) and
    Internet (60 zł/month, opt-out), VAT 0 for easy numbers."""

    def service(code: str, name: str, order: int, **fields: Any) -> UtilityService:
        return UtilityService.objects.create(
            apartment=apartment, code=code, name=name, sort_order=order, **fields
        )

    def tariff(service: UtilityService, split: str, *components: tuple[str, str]) -> None:
        version = TariffVersion.objects.create(
            utility_service=service,
            name=service.name,
            valid_from=date(2026, 1, 1),
            vat_rate=D(0),
            split_method=split,
        )
        for kind, price in components:
            version.components.create(name=kind, component_type=kind, unit_price_net=D(price))

    gas = service("GAS", "Gaz", 0, is_metered=True)
    trash = service("TRASH", "Śmieci", 1)
    internet = service("INTERNET", "Internet", 2, allow_opt_out=True)
    tariff(gas, "BY_ROOM_WEIGHT", ("VARIABLE_UNIT", "1"), ("FIXED_MONTHLY_PRORATED", "30"))
    tariff(trash, "EQUAL", ("PER_PERSON", "10.80"))
    tariff(internet, "EQUAL", ("FIXED_MONTHLY_PRORATED", "60"))
    meter = Meter.objects.create(utility_service=gas, name="Gazomierz")
    return SimpleNamespace(gas=gas, trash=trash, internet=internet, meter=meter)


@pytest.fixture
def owner_client(owner: User, api: Callable[[User], Client]) -> Client:
    return api(owner)


def periods_url(apartment: Apartment) -> str:
    return f"/api/apartments/{apartment.pk}/billing-periods/"


def post(client: Client, url: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(url, body or {}, content_type=JSON)


def new_period(client: Client, apartment: Apartment, **fields: Any) -> dict[str, Any]:
    response = post(client, periods_url(apartment), {"year": 2026, "month": 6} | fields)
    assert response.status_code == 201, response.json()
    return dict(response.json())


def add_entry(client: Client, apartment: Apartment, period: dict[str, Any], **body: Any) -> Any:
    return post(client, f"{periods_url(apartment)}{period['id']}/entries/", body)


def gas_reading(media: SimpleNamespace, after: str, before: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "utility_service_id": media.gas.pk,
        "readings": [{"meter_id": media.meter.pk, "value_after": after}],
    }
    if before is not None:
        body["readings"][0]["value_before"] = before
    return body


def publish(client: Client, apartment: Apartment, period: dict[str, Any], **body: Any) -> Any:
    return post(client, f"{periods_url(apartment)}{period['id']}/publish/", body)


def by_tenancy(period: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {s["tenancy_id"]: s for s in period["shares"]}


def media_of(share: dict[str, Any], service: UtilityService) -> str:
    return str(share["media_breakdown"][str(service.pk)])


def test_spec2_move_out_mid_month_with_individual_rents(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
    media: SimpleNamespace,
) -> None:
    jacek = make_tenancy(owner, rooms[0])
    kamil = make_tenancy(
        make_user("kamil@example.com"), rooms[1], end=date(2026, 6, 15), status="ARCHIVED"
    )
    mikolaj = make_tenancy(make_user("mikolaj@example.com"), rooms[2])
    Tenancy.objects.filter(pk=kamil.pk).update(monthly_rent=D("1000.00"))
    Tenancy.objects.filter(pk=mikolaj.pk).update(monthly_rent=D("900.00"))

    # Sub-period A: 15 days, 3 people, rent included
    a = new_period(
        owner_client,
        apartment,
        period_type="MOVE_OUT",
        date_from="2026-06-01",
        date_to="2026-06-15",
        include_rent=True,
    )
    assert (
        add_entry(owner_client, apartment, a, **gas_reading(media, "110", "100")).status_code == 201
    )
    add_entry(owner_client, apartment, a, utility_service_id=media.trash.pk)
    add_entry(owner_client, apartment, a, utility_service_id=media.internet.pk)
    a = publish(owner_client, apartment, a).json()

    # Sub-period B: 15 days, 2 people; value_before carried over from A
    b = new_period(
        owner_client,
        apartment,
        period_type="PARTIAL_SUBPERIOD",
        date_from="2026-06-16",
        date_to="2026-06-30",
        include_rent=True,
    )
    entry = add_entry(owner_client, apartment, b, **gas_reading(media, "115")).json()
    assert (entry["readings"][0]["value_before"], entry["warnings"]) == ("110.000", [])
    add_entry(owner_client, apartment, b, utility_service_id=media.trash.pk)
    add_entry(owner_client, apartment, b, utility_service_id=media.internet.pk)
    b = publish(owner_client, apartment, b).json()

    assert (a["label"], b["label"]) == ("01.06-15.06.2026", "16.06-30.06.2026")
    shares_a, shares_b = by_tenancy(a), by_tenancy(b)
    # Rent prorated by days of the month, individual per tenant (the owner pays none)
    assert [shares_a[t.pk]["rent_amount"] for t in (jacek, kamil, mikolaj)] == [
        "0.00",
        "500.00",
        "450.00",
    ]
    assert set(shares_b) == {jacek.pk, mikolaj.pk}
    assert shares_b[mikolaj.pk]["rent_amount"] == "450.00"
    # Fixed costs scale with the days: Internet 60 x 15/30 per sub-period, trash per person-month
    entries_a = {e["utility_service_id"]: e for e in a["entries"]}
    entries_b = {e["utility_service_id"]: e for e in b["entries"]}
    assert entries_a[media.internet.pk]["calculated_cost_gross"] == "30.00"
    assert entries_b[media.internet.pk]["calculated_cost_gross"] == "30.00"
    assert entries_a[media.trash.pk]["calculated_cost_gross"] == "16.20"  # 3 x 15/30 x 10.80
    assert entries_b[media.trash.pk]["calculated_cost_gross"] == "10.80"  # 2 x 15/30 x 10.80
    # Gas: usage 10 + 30 x 15/30 = 25.00 in A, usage 5 + 15 = 20.00 in B; vacancy normalizes
    assert entries_a[media.gas.pk]["calculated_cost_gross"] == "25.00"
    assert [media_of(shares_b[t.pk], media.gas) for t in (jacek, mikolaj)] == ["12.57", "7.43"]
    for period in (a, b):
        total = sum(D(s["media_total"]) for s in period["shares"])
        assert total == D(period["total_gross"])
        assert all(s["days_present"] == 15 for s in period["shares"])


def test_spec6_partial_payments_due_date_and_reminders(
    apartment: Apartment,
    rooms: list[Room],
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> None:
    kamil = make_user("kamil@example.com")
    make_tenancy(kamil, rooms[1])
    period = new_period(owner_client, apartment, month=1)
    add_entry(
        owner_client,
        apartment,
        period,
        utility_service_id=media.internet.pk,
        override_cost_gross="459.89",
    )

    period = publish(owner_client, apartment, period).json()

    due = timezone.localdate() + timedelta(days=7)
    assert (period["status"], period["due_date"]) == ("PUBLISHED", due.isoformat())
    share = period["shares"][0]
    assert (share["grand_total"], share["payment_status"], share["due_date"]) == (
        "459.89",
        "UNPAID",
        due.isoformat(),
    )
    pay_url = f"/api/shares/{share['id']}/payments/"

    response = post(owner_client, pay_url, {"amount": "200.00", "paid_at": "2026-02-05"})
    assert response.status_code == 201
    share = owner_client.get(f"/api/shares/{share['id']}/").json()
    assert (share["amount_paid"], share["remaining_amount"], share["payment_status"]) == (
        "200.00",
        "259.89",
        "PARTIAL",
    )
    assert [s.pk for s in overdue_shares(due + timedelta(days=1))] == [share["id"]]
    assert list(overdue_shares(due)) == []  # not late on the due date itself

    second = post(
        owner_client,
        pay_url,
        {"amount": "259.89", "paid_at": "2026-02-07", "payment_method": "BLIK"},
    )
    share = owner_client.get(f"/api/shares/{share['id']}/").json()
    assert (share["remaining_amount"], share["payment_status"]) == ("0.00", "PAID")
    assert share["settled_at"] is not None
    assert list(overdue_shares(due + timedelta(days=1))) == []

    # The tenant sees his share and its payments, but records nothing
    tenant = api(kamil)
    assert len(tenant.get(f"/api/shares/{share['id']}/").json()["payments"]) == 2
    assert post(tenant, pay_url, {"amount": "1.00", "paid_at": "2026-02-07"}).status_code == 403
    assert tenant.delete(f"/api/payments/{second.json()['id']}/").status_code == 403

    assert owner_client.delete(f"/api/payments/{second.json()['id']}/").status_code == 204
    share = owner_client.get(f"/api/shares/{share['id']}/").json()
    assert (share["payment_status"], share["remaining_amount"], share["settled_at"]) == (
        "PARTIAL",
        "259.89",
        None,
    )


def test_period_defaults_entries_and_tariff_pick(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
    media: SimpleNamespace,
) -> None:
    make_tenancy(owner, rooms[0])
    period = new_period(owner_client, apartment, month=2)
    assert (period["date_from"], period["date_to"], period["days_in_month"]) == (
        "2026-02-01",
        "2026-02-28",
        28,
    )
    assert (period["label"], period["status"], period["include_rent"]) == (
        "02/2026",
        "DRAFT",
        False,
    )

    first = add_entry(owner_client, apartment, period, utility_service_id=media.internet.pk)
    assert (
        first.json()["tariff_version_id"]
        == TariffVersion.objects.get(utility_service=media.internet).pk
    )
    again = add_entry(owner_client, apartment, period, utility_service_id=media.internet.pk)
    assert again.json()["code"] == "entry_exists"

    no_tariff = UtilityService.objects.create(
        apartment=apartment, code="CUSTOM", name="Sprzątaczka"
    )
    assert (
        add_entry(owner_client, apartment, period, utility_service_id=no_tariff.pk).json()["code"]
        == "tariff_missing"
    )
    # A second period of the same month is allowed (sub-periods: no unique year + month)
    assert new_period(owner_client, apartment, month=2)["id"] != period["id"]


def test_a_period_with_every_utility_at_once(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
    media: SimpleNamespace,
) -> None:
    """G7 of stage 6: entries of the active utilities (tariff by date), the owner types readings."""
    make_tenancy(owner, rooms[0])
    UtilityService.objects.create(apartment=apartment, code="CUSTOM", name="Sprzątaczka")
    UtilityService.objects.create(
        apartment=apartment, code="WATER", name="Stara woda", is_active=False
    )
    june = new_period(owner_client, apartment, with_entries=True)
    entries = {e["utility_service_name"]: e for e in june["entries"]}
    assert list(entries) == ["Gaz", "Śmieci", "Internet"]
    assert june["missing_utilities"] == ["Sprzątaczka"]  # no tariff; the inactive one is not
    assert entries["Gaz"]["warnings"] == [{"code": "reading_missing"} | NO_DETAILS]
    assert entries["Śmieci"]["warnings"] == entries["Internet"]["warnings"] == []
    assert entries["Gaz"]["tariff_version_id"] == media.gas.tariffs.get().pk

    url = f"{periods_url(apartment)}{june['id']}/entries/{entries['Gaz']['id']}/"
    body = {"readings": [{"meter_id": media.meter.pk, "value_before": "100", "value_after": "110"}]}
    assert owner_client.patch(url, body, content_type=JSON).json()["warnings"] == []
    detail = owner_client.get(f"{periods_url(apartment)}{june['id']}/").json()
    assert detail["missing_utilities"] == ["Sprzątaczka"]
    published = publish(owner_client, apartment, june).json()
    assert published["missing_utilities"] == []  # only drafts say what is missing
    assert published["total_gross"] == "110.80"  # gas 10 + 30, trash 10.80, Internet 60

    plain = new_period(owner_client, apartment, month=7)  # as before: without entries
    assert plain["entries"] == [] and plain["missing_utilities"] == [
        "Gaz",
        "Sprzątaczka",
        "Śmieci",
        "Internet",
    ]  # by sort order, then as added


NO_DETAILS = {"meter_id": None, "expected": None, "actual": None, "tariff_version_id": None}


def test_readings_are_validated_suggested_and_gaps_only_warn(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
    media: SimpleNamespace,
) -> None:
    make_tenancy(owner, rooms[0])
    march = new_period(owner_client, apartment, month=3)
    response = add_entry(owner_client, apartment, march, **gas_reading(media, "3268"))
    assert response.json()["code"] == "invalid_reading"  # no history: value_before needed
    response = add_entry(owner_client, apartment, march, **gas_reading(media, "3200", "3233"))
    assert response.json()["code"] == "invalid_reading"  # after < before
    other_meter = Meter.objects.create(utility_service=media.trash, name="X")
    body = {
        "utility_service_id": media.gas.pk,
        "readings": [{"meter_id": other_meter.pk, "value_before": "1", "value_after": "2"}],
    }
    assert (
        add_entry(owner_client, apartment, march, **body).json()["code"] == "meter_not_of_service"
    )
    assert (
        add_entry(owner_client, apartment, march, **gas_reading(media, "3268", "3233")).status_code
        == 201
    )

    april = new_period(owner_client, apartment, month=4)
    suggestions = owner_client.get(
        f"{periods_url(apartment)}{april['id']}/reading-suggestions/"
    ).json()
    assert suggestions == [
        {
            "utility_service_id": media.gas.pk,
            "meter_id": media.meter.pk,
            "meter_name": "Gazomierz",
            "value_before": "3268.000",
        }
    ]
    # The March -> April gap of the 2026 sheet: editable, with a soft warning, not a block
    entry = add_entry(owner_client, apartment, april, **gas_reading(media, "3300.8", "3289.9"))
    assert entry.status_code == 201
    assert entry.json()["warnings"] == [
        {
            "code": "reading_gap",
            "meter_id": media.meter.pk,
            "expected": "3268.000",
            "actual": "3289.900",
            "tariff_version_id": None,
        }
    ]

    patched = owner_client.patch(
        f"{periods_url(apartment)}{april['id']}/entries/{entry.json()['id']}/",
        {
            "readings": [
                {"meter_id": media.meter.pk, "value_before": "3268", "value_after": "3300.8"}
            ]
        },
        content_type=JSON,
    )
    assert patched.json()["warnings"] == []


def test_publish_reopen_and_republish(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
    media: SimpleNamespace,
) -> None:
    make_tenancy(owner, rooms[0])
    period = new_period(owner_client, apartment, month=5)
    assert publish(owner_client, apartment, period).json()["code"] == "no_entries"
    add_entry(owner_client, apartment, period, utility_service_id=media.internet.pk)

    Room.objects.filter(pk=rooms[2].pk).update(cost_weight=D("0.2000"))
    assert publish(owner_client, apartment, period).json()["code"] == "room_weights_not_one"
    Room.objects.filter(pk=rooms[2].pk).update(cost_weight=D("0.2611"))

    published = publish(owner_client, apartment, period, due_date="2026-06-20").json()
    assert (published["status"], published["due_date"]) == ("PUBLISHED", "2026-06-20")
    url = f"{periods_url(apartment)}{period['id']}/"
    assert (
        owner_client.patch(url, {"notes": "x"}, content_type=JSON).json()["code"]
        == "period_not_draft"
    )
    assert (
        add_entry(owner_client, apartment, period, utility_service_id=media.trash.pk).json()["code"]
        == "period_not_draft"
    )
    share = published["shares"][0]
    post(
        owner_client,
        f"/api/shares/{share['id']}/payments/",
        {"amount": "10.00", "paid_at": "2026-06-05"},
    )

    assert post(owner_client, f"{url}reopen/").json()["status"] == "DRAFT"
    entry_id = published["entries"][0]["id"]
    owner_client.patch(
        f"{url}entries/{entry_id}/", {"override_cost_gross": "50.00"}, content_type=JSON
    )
    republished = publish(owner_client, apartment, period).json()
    share = republished["shares"][0]
    # The correction keeps the due date and the payment
    assert (republished["due_date"], share["grand_total"], share["amount_paid"]) == (
        "2026-06-20",
        "50.00",
        "10.00",
    )
    assert share["payment_status"] == "PARTIAL"
    post(owner_client, f"{url}reopen/")
    assert owner_client.delete(url).json()["code"] == "share_has_payments"


def test_manual_adjustment_only_in_draft(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
    media: SimpleNamespace,
) -> None:
    make_tenancy(owner, rooms[0])
    period = new_period(owner_client, apartment, month=7)
    add_entry(owner_client, apartment, period, utility_service_id=media.internet.pk)
    period = post(owner_client, f"{periods_url(apartment)}{period['id']}/recalculate/").json()
    share_url = f"/api/shares/{period['shares'][0]['id']}/"

    response = owner_client.patch(share_url, {"manual_adjustment": "-10.00"}, content_type=JSON)
    assert (response.json()["grand_total"], response.json()["media_total"]) == ("50.00", "60.00")
    period = post(owner_client, f"{periods_url(apartment)}{period['id']}/recalculate/").json()
    assert period["shares"][0]["grand_total"] == "50.00"  # recalculation keeps it

    publish(owner_client, apartment, period)
    response = owner_client.patch(share_url, {"manual_adjustment": "0"}, content_type=JSON)
    assert response.json()["code"] == "period_not_draft"
    response = owner_client.patch(
        share_url, {"due_date": "2026-08-31", "transfer_title": "Media lipiec"}, content_type=JSON
    )
    assert (response.json()["due_date"], response.json()["transfer_title"]) == (
        "2026-08-31",
        "Media lipiec",
    )


def test_participant_sees_published_periods_and_only_his_share(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> None:
    make_tenancy(owner, rooms[0])
    kamil = make_user("kamil@example.com")
    make_tenancy(kamil, rooms[1])
    published = new_period(owner_client, apartment, month=8)
    add_entry(owner_client, apartment, published, utility_service_id=media.internet.pk)
    publish(owner_client, apartment, published)
    draft = new_period(owner_client, apartment, month=9)
    client = api(kamil)

    assert [p["id"] for p in client.get(periods_url(apartment)).json()] == [published["id"]]
    detail = client.get(f"{periods_url(apartment)}{published['id']}/").json()
    assert [s["display_name"] for s in detail["shares"]] == ["kamil"]
    assert detail["total_gross"] == "60.00"
    assert client.get(f"{periods_url(apartment)}{draft['id']}/").status_code == 404
    owner_share = by_tenancy(owner_client.get(f"{periods_url(apartment)}{published['id']}/").json())
    other = next(s for s in owner_share.values() if s["display_name"] == "Jacek")
    assert client.get(f"/api/shares/{other['id']}/").status_code == 404
    assert post(client, f"{periods_url(apartment)}{draft['id']}/recalculate/").status_code == 403
    stranger = api(make_user("obcy@example.com"))
    assert stranger.get(periods_url(apartment)).status_code == 404
    assert stranger.get(f"/api/shares/{other['id']}/").status_code == 404


def test_review_fixes_dates_due_dates_negative_totals_and_warnings(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
    api: Callable[[User], Client],
    media: SimpleNamespace,
) -> None:
    make_tenancy(owner, rooms[0])
    kamil = make_user("kamil@example.com")
    make_tenancy(kamil, rooms[1])
    url = periods_url(apartment)
    outside = post(
        owner_client,
        url,
        {"year": 2026, "month": 10, "date_from": "2026-10-01", "date_to": "2026-11-02"},
    )
    assert outside.json()["code"] == "invalid_dates"

    period = new_period(owner_client, apartment, month=10)
    add_entry(owner_client, apartment, period, utility_service_id=media.internet.pk)
    period = publish(owner_client, apartment, period, due_date="2026-11-10").json()
    jacek_share = next(s for s in period["shares"] if s["display_name"] == "Jacek")
    share_url = f"/api/shares/{jacek_share['id']}/"
    # Participant cannot change a share, the owner moves one due date
    assert (
        api(kamil).patch(share_url, {"due_date": "2026-12-01"}, content_type=JSON).status_code
        == 403
    )
    owner_client.patch(share_url, {"due_date": "2026-11-20"}, content_type=JSON)

    post(owner_client, f"{url}{period['id']}/reopen/")
    response = owner_client.patch(share_url, {"manual_adjustment": "-31.00"}, content_type=JSON)
    assert response.json()["code"] == "negative_total"  # 30.00 - 31.00
    payment = post(
        owner_client, f"{share_url}payments/", {"amount": "5.00", "paid_at": "2026-11-05"}
    )
    assert payment.json()["code"] == "period_not_published"

    period = publish(owner_client, apartment, period).json()
    due = {s["display_name"]: s["due_date"] for s in period["shares"]}
    assert due == {"Jacek": "2026-11-20", "kamil": "2026-11-10"}  # the moved one is kept

    # A tariff pinned before a newer one was added only warns
    post(owner_client, f"{url}{period['id']}/reopen/")
    internet_tariff = TariffVersion.objects.get(utility_service=media.internet)
    internet_tariff.valid_from = date(2026, 11, 1)
    internet_tariff.save()
    detail = owner_client.get(f"{url}{period['id']}/").json()
    assert detail["entries"][0]["warnings"] == [
        {
            "code": "tariff_not_valid",
            "meter_id": None,
            "expected": None,
            "actual": None,
            "tariff_version_id": internet_tariff.pk,
        }
    ]


def test_recalculation_does_not_drop_a_share_with_payments(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    owner_client: Client,
    media: SimpleNamespace,
) -> None:
    make_tenancy(owner, rooms[0])
    kamil = make_tenancy(make_user("kamil@example.com"), rooms[1])
    period = new_period(owner_client, apartment, month=11)
    add_entry(owner_client, apartment, period, utility_service_id=media.internet.pk)
    period = publish(owner_client, apartment, period).json()
    kamil_share = by_tenancy(period)[kamil.pk]
    post(
        owner_client,
        f"/api/shares/{kamil_share['id']}/payments/",
        {"amount": "30.00", "paid_at": "2026-12-01"},
    )
    post(owner_client, f"{periods_url(apartment)}{period['id']}/reopen/")
    # Kamil's stay is corrected to have ended before November
    Tenancy.objects.filter(pk=kamil.pk).update(end_date=date(2026, 10, 31), status="ARCHIVED")
    response = post(owner_client, f"{periods_url(apartment)}{period['id']}/recalculate/")
    assert response.status_code == 409
    assert response.json()["code"] == "share_has_payments"


def test_apartment_with_billing_periods_cannot_be_deleted(
    apartment: Apartment, owner_client: Client
) -> None:
    new_period(owner_client, apartment, month=1)
    response = owner_client.delete(f"/api/apartments/{apartment.pk}/")
    assert response.status_code == 409
