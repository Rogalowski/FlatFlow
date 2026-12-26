from collections.abc import Callable
from datetime import date
from decimal import Decimal as D

import pytest
from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.core.errors import ApiError
from apps.expenses import services
from apps.expenses.models import SharedExpense
from apps.notifications.models import Notification

JSON = "application/json"
DEC_2026, JAN_2027 = date(2026, 12, 15), date(2027, 1, 1)


def buy(apartment: Apartment, who: User, amount: str, day: date = date(2026, 3, 1)) -> None:
    SharedExpense.objects.create(
        apartment=apartment,
        paid_by=who,
        created_by=who,
        expense_date=day,
        billing_year=day.year,
        amount=D(amount),
        description="x",
    )


@pytest.fixture
def people(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> dict[str, User]:
    przemek = make_user("przemek@example.com", "Przemek")
    remik = make_user("remik@example.com", "Remik")
    make_tenancy(owner, rooms[0])
    make_tenancy(przemek, rooms[1])
    make_tenancy(remik, rooms[2], start=date(2026, 11, 1))
    return {"jacek": owner, "przemek": przemek, "remik": remik}


def test_spec7_join_equalization_and_year_rollover(
    apartment: Apartment, owner: User, people: dict[str, User]
) -> None:
    jacek, przemek, remik = people["jacek"], people["przemek"], people["remik"]
    buy(apartment, jacek, "100.00")
    buy(apartment, jacek, "50.00")
    buy(apartment, przemek, "120.00")

    # Remik moves in on 1.11: he starts at the lowest sum of the others (150 vs 120 -> 120)
    entry = services.equalize_join(apartment, owner, remik.pk, 2026, DEC_2026)
    assert (entry.entry_type, entry.amount, entry.paid_by) == (
        "JOIN_EQUALIZATION",
        D("120.00"),
        remik,
    )
    with pytest.raises(ApiError) as again:
        services.equalize_join(apartment, owner, remik.pk, 2026, DEC_2026)
    assert again.value.code == "already_equalized"

    state = services.summary(apartment, 2026, DEC_2026)
    assert [(r["display_name"], r["total"]) for r in state["residents"]] == [
        ("Jacek", D("150.00")),
        ("Przemek", D("120.00")),
        ("Remik", D("120.00")),
    ]
    assert state["next_user_id"] == przemek.pk  # tie with Remik: the longer stay first

    # Closing 2026 carries only the differences above the minimum into 2027
    # not before it is over
    with pytest.raises(ApiError) as early:
        services.rollover_year(apartment, owner, 2026, date(2026, 12, 31))
    assert early.value.code == "year_not_over"
    assert not services.is_closed(apartment, 2026)
    carried = services.rollover_year(apartment, owner, 2026, JAN_2027)
    assert services.is_closed(apartment, 2026)
    assert [(e.paid_by, e.amount, e.billing_year, e.expense_date) for e in carried] == [
        (jacek, D("30.00"), 2027, date(2027, 1, 1))
    ]
    next_year = services.summary(apartment, 2027, date(2027, 1, 10))
    assert [r["total"] for r in next_year["residents"]] == [D("30.00"), D("0.00"), D("0.00")]
    assert next_year["next_user_id"] == przemek.pk
    with pytest.raises(ApiError) as twice:
        services.rollover_year(apartment, owner, 2026, JAN_2027)
    assert twice.value.code == "rollover_done"


def test_purchases_permissions_and_notification(
    apartment: Apartment,
    owner: User,
    people: dict[str, User],
    api: Callable[[User], Client],
    make_user: Callable[..., User],
) -> None:
    url = f"/api/apartments/{apartment.pk}/expenses/"
    przemek = api(people["przemek"])
    response = przemek.post(
        url,
        {"expense_date": "2026-03-02", "amount": "25.50", "description": "Płyn"},
        content_type=JSON,
    )
    assert response.status_code == 201
    expense = response.json()
    assert (expense["paid_by_name"], expense["billing_year"], expense["entry_type"]) == (
        "Przemek",
        2026,
        "PURCHASE",
    )
    # The others get an In-App notice (no e-mail)
    notice = Notification.objects.get(recipient=owner, event_type="EXPENSE_ADDED")
    assert notice.email_sent is False
    assert "Płyn" in notice.title

    # A participant buys only for himself and adds no equalizations or adjustments
    for_jacek = przemek.post(
        url,
        {"expense_date": "2026-03-02", "amount": "5", "paid_by_id": owner.pk},
        content_type=JSON,
    )
    assert for_jacek.json()["paid_by_id"] == people["przemek"].pk
    adjustment = {"expense_date": "2026-03-02", "amount": "-5", "entry_type": "ADJUSTMENT"}
    assert przemek.post(url, adjustment, content_type=JSON).status_code == 403
    assert (
        przemek.post(url, {"expense_date": "2026-03-02", "amount": "0"}, content_type=JSON).json()[
            "code"
        ]
        == "invalid_amount"
    )
    assert (
        przemek.post(
            f"{url}equalize-join/", {"user_id": people["remik"].pk}, content_type=JSON
        ).status_code
        == 403
    )

    # Own entries only
    jacek = api(owner)
    own = jacek.post(url, {"expense_date": "2026-03-03", "amount": "10"}, content_type=JSON).json()
    assert (
        przemek.patch(f"{url}{own['id']}/", {"amount": "1"}, content_type=JSON).status_code == 403
    )
    assert przemek.delete(f"{url}{own['id']}/").status_code == 403
    assert (
        przemek.patch(f"{url}{expense['id']}/", {"amount": "26.00"}, content_type=JSON).json()[
            "amount"
        ]
        == "26.00"
    )
    assert jacek.delete(f"{url}{expense['id']}/").status_code == 204
    assert jacek.post(url, adjustment, content_type=JSON).status_code == 201

    # Remik did not live here on 2.03; a stranger sees nothing
    late = {"expense_date": "2026-03-02", "amount": "5", "paid_by_id": people["remik"].pk}
    assert jacek.post(url, late, content_type=JSON).json()["code"] == "not_a_resident"
    assert api(make_user("obcy@example.com")).get(url).status_code == 404
    assert len(przemek.get(f"{url}?year=2026").json()) == 3
