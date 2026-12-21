from collections.abc import Callable
from datetime import date

import pytest
from django.core import mail
from django.test import Client

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.cleaning.models import CleaningDutyType, CleaningTaskAssignment
from apps.notifications.models import Notification

JSON = "application/json"
WEEK = "2026-06-08"  # a Monday


@pytest.fixture
def house(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
) -> dict[str, User]:
    kamil = make_user("kamil@example.com", "Kamil", language="pl")
    ola = make_user("ola@example.com", "Ola", language="en")
    make_tenancy(owner, rooms[0])
    make_tenancy(kamil, rooms[1])
    make_tenancy(ola, rooms[2])
    return {"jacek": owner, "kamil": kamil, "ola": ola}


@pytest.fixture
def duties(apartment: Apartment) -> dict[str, CleaningDutyType]:
    return {
        name: CleaningDutyType.objects.create(
            apartment=apartment, name=name, is_default=name == "Całe mieszkanie"
        )
        for name in ("Całe mieszkanie", "Kuchnia", "Łazienka")
    }


def url(apartment: Apartment, path: str) -> str:
    return f"/api/apartments/{apartment.pk}/{path}"


def names(assignment_id: int) -> set[str]:
    users = CleaningTaskAssignment.objects.get(pk=assignment_id).assigned_users
    return set(users.values_list("display_name", flat=True))


def test_spec8_week_and_day_duties_for_one_or_more_people(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
    make_user: Callable[..., User],
) -> None:
    owner, kamil, ola = (api(house[n]) for n in ("jacek", "kamil", "ola"))
    slot = owner.post(
        url(apartment, "cleaning-slots/"), {"week_start": WEEK}, content_type=JSON
    ).json()
    assert (slot["week_end"], slot["iso_week"]) == ("2026-06-14", 24)
    assignments = url(apartment, f"cleaning-slots/{slot['id']}/assignments/")

    week = owner.post(
        assignments,
        {"duty_type_id": duties["Całe mieszkanie"].pk, "user_ids": [house["kamil"].pk]},
        content_type=JSON,
    )
    day = owner.post(
        assignments,
        {
            "duty_type_id": duties["Kuchnia"].pk,
            "assigned_date": "2026-06-10",
            "user_ids": [house["kamil"].pk, house["ola"].pk],
        },
        content_type=JSON,
    )
    assert week.status_code == day.status_code == 201
    assert week.json()["assigned_date"] is None
    assert [u["display_name"] for u in day.json()["users"]] == ["Kamil", "Ola"]

    outside = {
        "duty_type_id": duties["Łazienka"].pk,
        "assigned_date": "2026-06-15",
        "user_ids": [house["ola"].pk],
    }
    assert owner.post(assignments, outside, content_type=JSON).json()["code"] == "invalid_dates"
    stranger = make_user("obcy@example.com")
    alien = {"duty_type_id": duties["Łazienka"].pk, "user_ids": [stranger.pk]}
    assert owner.post(assignments, alien, content_type=JSON).json()["code"] == "not_a_resident"
    assert (
        owner.post(
            url(apartment, "cleaning-slots/"), {"week_start": "2026-06-09"}, content_type=JSON
        ).json()["code"]
        == "not_a_monday"
    )

    # Permissions: participants read and tick off their own duties only
    assert (
        kamil.post(
            assignments,
            {"duty_type_id": duties["Łazienka"].pk, "user_ids": [house["kamil"].pk]},
            content_type=JSON,
        ).status_code
        == 403
    )
    calendar = ola.get(
        url(apartment, "cleaning-slots/?date_from=2026-06-01&date_to=2026-06-30")
    ).json()
    assert [len(s["assignments"]) for s in calendar] == [2]
    status_url = f"/api/cleaning-assignments/{week.json()['id']}/status/"
    assert ola.patch(status_url, {"status": "DONE"}, content_type=JSON).status_code == 403
    done = kamil.patch(status_url, {"status": "DONE"}, content_type=JSON).json()
    assert (done["status"], done["completed_by_id"]) == ("DONE", house["kamil"].pk)
    assert (
        ola.patch(
            f"/api/cleaning-assignments/{day.json()['id']}/status/",
            {"status": "DONE"},
            content_type=JSON,
        ).status_code
        == 200
    )
    back = owner.patch(status_url, {"status": "PENDING"}, content_type=JSON).json()
    assert (back["status"], back["completed_at"]) == ("PENDING", None)
    assert api(stranger).get(url(apartment, "cleaning-slots/")).status_code == 404


def test_nobody_week_and_rotation(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    owner = api(house["jacek"])
    nobody = owner.post(
        url(apartment, "cleaning-slots/"),
        {"week_start": "2026-06-15", "is_skipped": True},
        content_type=JSON,
    ).json()
    rotation = {"week_start": WEEK, "weeks": 4, "duty_type_id": duties["Całe mieszkanie"].pk}
    weeks = owner.post(
        url(apartment, "cleaning-slots/generate-rotation/"), rotation, content_type=JSON
    ).json()
    turns = [[u["display_name"] for a in w["assignments"] for u in a["users"]] for w in weeks]
    assert turns == [["Jacek"], [], ["Kamil"], ["Ola"]]  # a 'nobody' week uses no turn
    assert weeks[1]["id"] == nobody["id"]
    again = owner.post(
        url(apartment, "cleaning-slots/generate-rotation/"), rotation, content_type=JSON
    ).json()
    assert [len(w["assignments"]) for w in again] == [1, 0, 1, 1]  # nothing doubled
    late = {"duty_type_id": duties["Kuchnia"].pk, "user_ids": [house["ola"].pk]}
    response = owner.post(
        url(apartment, f"cleaning-slots/{nobody['id']}/assignments/"), late, content_type=JSON
    )
    assert response.json()["code"] == "slot_skipped"


def test_spec9_swap_needs_the_others_consent_and_notifies_in_his_language(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    owner, kamil, ola = (api(house[n]) for n in ("jacek", "kamil", "ola"))
    slot = owner.post(
        url(apartment, "cleaning-slots/"), {"week_start": WEEK}, content_type=JSON
    ).json()
    assignments = url(apartment, f"cleaning-slots/{slot['id']}/assignments/")
    kamil_duty = owner.post(
        assignments,
        {"duty_type_id": duties["Całe mieszkanie"].pk, "user_ids": [house["kamil"].pk]},
        content_type=JSON,
    ).json()
    ola_duty = owner.post(
        assignments,
        {
            "duty_type_id": duties["Kuchnia"].pk,
            "assigned_date": "2026-06-12",
            "user_ids": [house["ola"].pk],
        },
        content_type=JSON,
    ).json()
    mail.outbox.clear()

    response = kamil.post(
        "/api/cleaning-swaps/",
        {
            "source_assignment_id": kamil_duty["id"],
            "target_user_id": house["ola"].pk,
            "target_assignment_id": ola_duty["id"],
            "message": "Wyjeżdżam",
        },
        content_type=JSON,
    )
    assert response.status_code == 201
    swap = response.json()

    # Ola (English) gets the request In-App and by e-mail, in English
    notice = Notification.objects.get(recipient=house["ola"], event_type="SWAP_REQUESTED")
    assert notice.title == "Kamil asks to swap a cleaning duty"
    assert notice.email_sent
    assert [m.to for m in mail.outbox] == [["ola@example.com"]]
    assert mail.outbox[0].subject == "FlatFlow: Kamil asks to swap a cleaning duty"
    # Nothing changes before she agrees
    assert set(
        CleaningTaskAssignment.objects.get(pk=kamil_duty["id"]).assigned_users.values_list(
            "display_name", flat=True
        )
    ) == {"Kamil"}
    assert (
        owner.post(
            f"/api/cleaning-swaps/{swap['id']}/respond/", {"accept": True}, content_type=JSON
        ).status_code
        == 404
    )
    assert (
        kamil.post(
            f"/api/cleaning-swaps/{swap['id']}/respond/", {"accept": True}, content_type=JSON
        ).status_code
        == 403
    )
    duplicate = {"source_assignment_id": kamil_duty["id"], "target_user_id": house["jacek"].pk}
    assert (
        kamil.post("/api/cleaning-swaps/", duplicate, content_type=JSON).json()["code"]
        == "swap_pending"
    )

    decided = ola.post(
        f"/api/cleaning-swaps/{swap['id']}/respond/", {"accept": True}, content_type=JSON
    ).json()
    assert decided["status"] == "ACCEPTED"
    assert (names(kamil_duty["id"]), names(ola_duty["id"])) == ({"Ola"}, {"Kamil"})
    # Kamil (Polish) learns the decision, the owner gets an In-App note
    answer = Notification.objects.get(recipient=house["kamil"], event_type="SWAP_DECIDED")
    assert (answer.title, answer.email_sent) == ("Zamiana sprzątania przyjęta", True)
    assert (
        Notification.objects.get(recipient=house["jacek"], event_type="SWAP_DECIDED").email_sent
        is False
    )
    assert (
        ola.post(
            f"/api/cleaning-swaps/{swap['id']}/respond/", {"accept": False}, content_type=JSON
        ).json()["code"]
        == "swap_closed"
    )
    assert [s["status"] for s in kamil.get("/api/cleaning-swaps/").json()] == ["ACCEPTED"]


def test_only_an_assigned_person_can_ask_for_a_swap(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    owner = api(house["jacek"])
    slot = owner.post(
        url(apartment, "cleaning-slots/"), {"week_start": WEEK}, content_type=JSON
    ).json()
    duty = owner.post(
        url(apartment, f"cleaning-slots/{slot['id']}/assignments/"),
        {"duty_type_id": duties["Kuchnia"].pk, "user_ids": [house["kamil"].pk]},
        content_type=JSON,
    ).json()
    body = {"source_assignment_id": duty["id"], "target_user_id": house["jacek"].pk}
    assert (
        api(house["ola"]).post("/api/cleaning-swaps/", body, content_type=JSON).status_code == 403
    )
    self_swap = {"source_assignment_id": duty["id"], "target_user_id": house["kamil"].pk}
    assert (
        api(house["kamil"])
        .post("/api/cleaning-swaps/", self_swap, content_type=JSON)
        .json()["code"]
        == "invalid_target"
    )


def test_a_stale_swap_is_cancelled_instead_of_corrupting_the_calendar(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    owner, kamil, ola = (api(house[n]) for n in ("jacek", "kamil", "ola"))
    slot = owner.post(
        url(apartment, "cleaning-slots/"), {"week_start": WEEK}, content_type=JSON
    ).json()
    assignments = url(apartment, f"cleaning-slots/{slot['id']}/assignments/")
    duty = owner.post(
        assignments,
        {"duty_type_id": duties["Kuchnia"].pk, "user_ids": [house["kamil"].pk]},
        content_type=JSON,
    ).json()
    swap = kamil.post(
        "/api/cleaning-swaps/",
        {"source_assignment_id": duty["id"], "target_user_id": house["ola"].pk},
        content_type=JSON,
    ).json()
    # The owner hands the duty to Ola himself before she answers
    owner.patch(
        url(apartment, f"cleaning-assignments/{duty['id']}/"),
        {"user_ids": [house["ola"].pk]},
        content_type=JSON,
    )

    response = ola.post(
        f"/api/cleaning-swaps/{swap['id']}/respond/", {"accept": True}, content_type=JSON
    )
    assert response.status_code == 409
    assert response.json()["code"] == "swap_stale"
    assert names(duty["id"]) == {"Ola"}
    assert [s["status"] for s in ola.get("/api/cleaning-swaps/").json()] == ["CANCELLED"]


def test_the_requester_withdraws_and_a_third_person_cannot_answer(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    owner, kamil, ola = (api(house[n]) for n in ("jacek", "kamil", "ola"))
    slot = owner.post(
        url(apartment, "cleaning-slots/"), {"week_start": WEEK}, content_type=JSON
    ).json()
    duty = owner.post(
        url(apartment, f"cleaning-slots/{slot['id']}/assignments/"),
        {"duty_type_id": duties["Kuchnia"].pk, "user_ids": [house["kamil"].pk]},
        content_type=JSON,
    ).json()
    body = {"source_assignment_id": duty["id"], "target_user_id": house["ola"].pk}
    swap = kamil.post("/api/cleaning-swaps/", body, content_type=JSON).json()
    assert (
        owner.post(
            f"/api/cleaning-swaps/{swap['id']}/respond/", {"accept": True}, content_type=JSON
        ).status_code
        == 404
    )
    assert ola.post(f"/api/cleaning-swaps/{swap['id']}/cancel/").status_code == 403
    assert kamil.post(f"/api/cleaning-swaps/{swap['id']}/cancel/").json()["status"] == "CANCELLED"
    assert (
        ola.post(
            f"/api/cleaning-swaps/{swap['id']}/respond/", {"accept": True}, content_type=JSON
        ).json()["code"]
        == "swap_closed"
    )
    # Withdrawn: a new request is possible
    assert kamil.post("/api/cleaning-swaps/", body, content_type=JSON).status_code == 201


def test_rotation_follows_who_lives_here_each_week(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    kamil, przemek = (
        make_user("kamil@example.com", "Kamil"),
        make_user("przemek@example.com", "Przemek"),
    )
    make_tenancy(owner, rooms[0])
    make_tenancy(kamil, rooms[1], end=date(2026, 9, 30), status="ARCHIVED")
    make_tenancy(przemek, rooms[1], start=date(2026, 10, 1))
    rotation = {
        "week_start": "2026-09-21",
        "weeks": 4,
        "duty_type_id": duties["Całe mieszkanie"].pk,
    }
    weeks = (
        api(owner)
        .post(url(apartment, "cleaning-slots/generate-rotation/"), rotation, content_type=JSON)
        .json()
    )
    turns = [[u["display_name"] for a in w["assignments"] for u in a["users"]] for w in weeks]
    # Kamil lives here until 30.09 (the week of 28.09 is still his turn); from the week of 5.10
    # Przemek, who moved in on 1.10, takes the next turn in line
    assert turns == [["Jacek"], ["Kamil"], ["Przemek"], ["Jacek"]]
