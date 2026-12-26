from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.cleaning.models import CleaningDutyType, CleaningSwapRequest, CleaningTaskAssignment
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
        == "not_a_week_start"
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


def test_spec9_swap_applies_at_once_the_other_confirms_and_is_told_in_his_language(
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
    assert notice.title == "Kamil hands a cleaning duty to you: Całe mieszkanie"
    assert "rejecting brings the previous schedule back" in notice.body
    assert notice.email_sent
    assert [m.to for m in mail.outbox] == [["ola@example.com"]]
    subject = "Mieszkownik: Kamil hands a cleaning duty to you: Całe mieszkanie"
    assert mail.outbox[0].subject == subject
    # H4 of stage 10 (the user's rule): the calendar takes the swap at once, the owner sees it
    assert (names(kamil_duty["id"]), names(ola_duty["id"])) == ({"Ola"}, {"Kamil"})
    activity = Notification.objects.get(recipient=house["jacek"], event_type="ACTIVITY")
    assert activity.title.startswith("Kamil: zamiana w grafiku sprzątania (czeka na potwierdzenie)")
    assert not Notification.objects.filter(
        recipient=house["ola"], event_type="ACTIVITY", title__contains="swap"
    )
    assert [s["status"] for s in owner.get("/api/cleaning-swaps/").json()] == ["PENDING"]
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
    # Already in the calendar: Kamil has nothing to hand over, Ola cannot pass it on before she
    # confirms
    duplicate = {"source_assignment_id": kamil_duty["id"], "target_user_id": house["jacek"].pk}
    assert kamil.post("/api/cleaning-swaps/", duplicate, JSON).json()["code"] == "not_assigned"
    assert (
        ola.post("/api/cleaning-swaps/", duplicate, content_type=JSON).json()["code"]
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


def test_a_cut_off_tenant_no_longer_sees_the_swaps_of_that_apartment(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    """Stage 9 review (S10): the swap list follows the access, like every apartment endpoint,
    and a waiting swap ends with the cut-off (the other side cannot accept it any more)."""
    owner, kamil, ola = (api(house[n]) for n in ("jacek", "kamil", "ola"))
    slot = owner.post(
        url(apartment, "cleaning-slots/"), {"week_start": WEEK}, content_type=JSON
    ).json()
    duty = owner.post(
        url(apartment, f"cleaning-slots/{slot['id']}/assignments/"),
        {"duty_type_id": duties["Kuchnia"].pk, "user_ids": [house["kamil"].pk]},
        content_type=JSON,
    ).json()
    swap = {"source_assignment_id": duty["id"], "target_user_id": house["ola"].pk}
    assert kamil.post("/api/cleaning-swaps/", swap, content_type=JSON).status_code == 201

    # Closing his earlier stay changes nothing: he still lives there
    stay = Tenancy.objects.get(apartment=apartment, user=house["kamil"])
    earlier = Tenancy.objects.create(
        apartment=apartment,
        room=stay.room,
        user=stay.user,
        role=stay.role,
        start_date=date(2025, 1, 1),
        end_date=date(2025, 6, 30),
        status=Tenancy.Status.ARCHIVED,
    )
    revoke = url(apartment, f"tenancies/{earlier.pk}/revoke-access/")
    assert owner.post(revoke, {"revoked": True}, content_type=JSON).status_code == 200
    assert [s["status"] for s in kamil.get("/api/cleaning-swaps/").json()] == ["PENDING"]

    # Kamil moves out, is cut off, and keeps a session through an apartment of his own
    Apartment.objects.create(owner=house["kamil"], name="Własne")
    Tenancy.objects.filter(pk=stay.pk).update(
        status=Tenancy.Status.ARCHIVED, end_date=date(2026, 6, 30)
    )
    revoke = url(apartment, f"tenancies/{stay.pk}/revoke-access/")
    assert owner.post(revoke, {"revoked": True}, content_type=JSON).status_code == 200
    assert kamil.get("/api/cleaning-swaps/").json() == []
    (waiting,) = ola.get("/api/cleaning-swaps/").json()
    assert waiting["status"] == "CANCELLED"
    answer = ola.post(
        f"/api/cleaning-swaps/{waiting['id']}/respond/", {"accept": True}, content_type=JSON
    )
    assert answer.json()["code"] == "swap_closed"
    assert names(duty["id"]) == {"Ola"}  # the swap was in the calendar; the cut-off keeps it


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


def test_the_owner_overrides_a_duty_and_its_waiting_swap_ends(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    """H5 of stage 10: the owner sets the people without asking anybody; the swap waiting for
    a confirmation ends as it is."""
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
    owner.patch(
        url(apartment, f"cleaning-assignments/{duty['id']}/"),
        {"user_ids": [house["jacek"].pk]},
        content_type=JSON,
    )

    response = ola.post(
        f"/api/cleaning-swaps/{swap['id']}/respond/", {"accept": False}, content_type=JSON
    )
    assert (response.status_code, response.json()["code"]) == (409, "swap_closed")
    assert names(duty["id"]) == {"Jacek"}
    assert [s["status"] for s in ola.get("/api/cleaning-swaps/").json()] == ["CANCELLED"]


def test_an_older_request_changes_the_calendar_only_when_accepted(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    """A request made before stage 10 (``applied_at`` empty) keeps the old rule; one whose
    duties changed since is cancelled (``swap_stale``) instead of corrupting the calendar."""
    owner, ola = api(house["jacek"]), api(house["ola"])
    slot = owner.post(
        url(apartment, "cleaning-slots/"), {"week_start": WEEK}, content_type=JSON
    ).json()
    assignments = url(apartment, f"cleaning-slots/{slot['id']}/assignments/")
    kitchen, bathroom = (
        CleaningTaskAssignment.objects.get(
            pk=owner.post(
                assignments,
                {"duty_type_id": duties[name].pk, "user_ids": [house["kamil"].pk]},
                content_type=JSON,
            ).json()["id"]
        )
        for name in ("Kuchnia", "Łazienka")
    )
    old = [
        CleaningSwapRequest.objects.create(
            apartment=apartment,
            requester=house["kamil"],
            target_user=house["ola"],
            source_assignment=duty,
        )
        for duty in (kitchen, bathroom)
    ]
    accepted = ola.post(
        f"/api/cleaning-swaps/{old[0].pk}/respond/", {"accept": True}, content_type=JSON
    )
    assert accepted.json()["status"] == "ACCEPTED"
    assert names(kitchen.pk) == {"Ola"}
    bathroom.assigned_users.set([house["jacek"]])  # changed before she answers
    stale = ola.post(
        f"/api/cleaning-swaps/{old[1].pk}/respond/", {"accept": True}, content_type=JSON
    )
    assert (stale.status_code, stale.json()["code"]) == (409, "swap_stale")
    assert names(bathroom.pk) == {"Jacek"}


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
    assert names(duty["id"]) == {"Ola"}
    assert kamil.post(f"/api/cleaning-swaps/{swap['id']}/cancel/").json()["status"] == "CANCELLED"
    assert names(duty["id"]) == {"Kamil"}  # withdrawn: the calendar goes back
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


def test_copies_the_duties_of_the_week_before(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    kamil = make_user("kamil@example.com", "Kamil")
    ola = make_user("ola@example.com", "Ola", language="en")
    make_tenancy(owner, rooms[0])
    make_tenancy(kamil, rooms[1], end=date(2026, 6, 14), status="ARCHIVED")
    make_tenancy(ola, rooms[2])
    jacek = api(owner)
    whole, kitchen, bathroom = duties.values()

    def duty(kind: CleaningDutyType, *people: User, **fields: str) -> int:
        slot, _ = apartment.cleaning_slots.get_or_create(
            week_start=date(2026, 6, 8),
            defaults={"week_end": date(2026, 6, 14), "iso_year": 2026, "iso_week": 24},
        )
        created = jacek.post(
            url(apartment, f"cleaning-slots/{slot.pk}/assignments/"),
            {"duty_type_id": kind.pk, "user_ids": [p.pk for p in people], **fields},
            content_type=JSON,
        )
        assert created.status_code == 201, created.json()
        return int(created.json()["id"])

    def copy(client: Client, week: str = "2026-06-15") -> Any:
        path = url(apartment, "cleaning-slots/copy-week/")
        return client.post(path, {"week_start": week}, content_type=JSON)

    assert copy(jacek).json()["code"] == "nothing_to_copy"
    assert not apartment.cleaning_slots.exists()  # a refusal leaves no empty week

    done = duty(whole, owner, kamil, note="okna")
    duty(kitchen, ola, assigned_date="2026-06-10")
    duty(kitchen, kamil, assigned_date="2026-06-11")  # moved out: nobody is left to do it
    duty(bathroom, ola)
    CleaningDutyType.objects.filter(pk=bathroom.pk).update(is_active=False)
    jacek.patch(f"/api/cleaning-assignments/{done}/status/", {"status": "DONE"}, content_type=JSON)
    Notification.objects.all().delete()

    assert copy(api(ola)).status_code == 403
    assert copy(api(make_user("obcy@example.com", "Obcy"))).status_code == 404
    assert copy(jacek, "2026-06-16").json()["code"] == "not_a_week_start"
    week = copy(jacek)
    assert week.status_code == 201, week.json()
    assert [
        (a["duty_name"], a["assigned_date"], [u["display_name"] for u in a["users"]], a["note"])
        for a in week.json()["assignments"]
    ] == [
        ("Całe mieszkanie", None, ["Jacek"], "okna"),
        ("Kuchnia", "2026-06-17", ["Ola"], ""),
    ]
    assert {a["status"] for a in week.json()["assignments"]} == {"PENDING"}
    told = Notification.objects.get()  # one notice for the whole week
    assert (told.recipient, told.title, told.body) == (
        ola,
        "Jacek: new cleaning rota \N{EN DASH} 15.06-21.06.2026",
        "Całe mieszkanie: Jacek\nKuchnia (17.06): Ola",
    )

    assert copy(jacek).json()["code"] == "nothing_to_copy"  # nothing doubled
    kept, day_duty = week.json()["assignments"]
    jacek.patch(
        url(apartment, f"cleaning-assignments/{kept['id']}/"),
        {"user_ids": [ola.pk]},
        content_type=JSON,
    )
    jacek.delete(url(apartment, f"cleaning-assignments/{day_duty['id']}/"))
    again = copy(jacek).json()["assignments"]  # only the missing one; the other keeps its people
    assert [(a["duty_name"], a["users"][0]["display_name"]) for a in again] == [
        ("Całe mieszkanie", "Ola"),
        ("Kuchnia", "Ola"),
    ]

    apartment.cleaning_slots.create(
        week_start=date(2026, 6, 22),
        week_end=date(2026, 6, 28),
        iso_year=2026,
        iso_week=26,
        is_skipped=True,
    )
    assert copy(jacek, "2026-06-22").json()["code"] == "slot_skipped"


def week_duty(
    owner: Client, apartment: Apartment, duty: CleaningDutyType, people: list[User]
) -> int:
    slot = owner.post(url(apartment, "cleaning-slots/"), {"week_start": WEEK}, content_type=JSON)
    slot_id = slot.json()["id"] if slot.status_code == 201 else apartment.cleaning_slots.get().pk
    created = owner.post(
        url(apartment, f"cleaning-slots/{slot_id}/assignments/"),
        {"duty_type_id": duty.pk, "user_ids": [p.pk for p in people]},
        content_type=JSON,
    )
    return int(created.json()["id"])


def test_a_rejection_brings_the_previous_people_back_unless_the_duty_is_done(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    """H4 of stage 10: the target rejects, the calendar goes back and the requester learns it
    by e-mail; a duty ticked off in the meantime stays as it is."""
    owner, kamil, ola = (api(house[n]) for n in ("jacek", "kamil", "ola"))
    kitchen = week_duty(owner, apartment, duties["Kuchnia"], [house["kamil"]])
    bathroom = week_duty(owner, apartment, duties["Łazienka"], [house["kamil"]])
    swaps = [
        kamil.post(
            "/api/cleaning-swaps/",
            {"source_assignment_id": duty, "target_user_id": house["ola"].pk},
            content_type=JSON,
        ).json()
        for duty in (kitchen, bathroom)
    ]
    assert names(kitchen) == names(bathroom) == {"Ola"}
    mail.outbox.clear()

    rejected = ola.post(
        f"/api/cleaning-swaps/{swaps[0]['id']}/respond/", {"accept": False}, content_type=JSON
    )
    assert rejected.json()["status"] == "REJECTED"
    assert names(kitchen) == {"Kamil"}
    told = Notification.objects.filter(recipient=house["kamil"], event_type="SWAP_DECIDED")
    assert told.get().body.endswith("Grafik wrócił do poprzedniego stanu.")
    assert [m.to for m in mail.outbox] == [["kamil@example.com"]]

    ola.patch(f"/api/cleaning-assignments/{bathroom}/status/", {"status": "DONE"}, JSON)
    ola.post(f"/api/cleaning-swaps/{swaps[1]['id']}/respond/", {"accept": False}, JSON)
    assert names(bathroom) == {"Ola"}  # she did it: nothing to give back
    assert told.latest("pk").body.endswith("więc zostaje bez zmian.")


def test_the_owner_asks_with_a_note_and_the_rejection_gives_the_duty_back(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    """H5 of stage 10: the owner hands Kamil's duty to Ola with a note; Ola confirms or rejects
    (Kamil gets it back and hears about it). Only the owner names someone else's duty."""
    owner, kamil, ola = (api(house[n]) for n in ("jacek", "kamil", "ola"))
    duty = week_duty(owner, apartment, duties["Kuchnia"], [house["kamil"]])
    body = {
        "source_assignment_id": duty,
        "from_user_id": house["kamil"].pk,
        "target_user_id": house["ola"].pk,
        "message": "Kamil is away this week",
    }
    resident = {**body, "from_user_id": house["ola"].pk}
    assert kamil.post("/api/cleaning-swaps/", resident, JSON).json()["code"] == "not_assigned"
    wrong = {**body, "from_user_id": house["ola"].pk}
    assert owner.post("/api/cleaning-swaps/", wrong, JSON).json()["code"] == "giver_not_assigned"
    swap = owner.post("/api/cleaning-swaps/", body, JSON).json()
    assert (swap["requester"]["display_name"], swap["from_user"]["display_name"]) == (
        "Jacek",
        "Kamil",
    )
    assert (swap["duty_name"], swap["status"]) == ("Kuchnia", "PENDING")
    assert names(duty) == {"Ola"}
    notice = Notification.objects.get(recipient=house["ola"], event_type="SWAP_REQUESTED")
    assert notice.title == "Jacek asks you to take over a duty: Kuchnia"
    assert "instead of Kamil" in notice.body
    assert "Note: Kamil is away this week" in notice.body
    # Kamil sees it in his list (his duty went away), but only Ola decides
    assert [s["id"] for s in kamil.get("/api/cleaning-swaps/").json()] == [swap["id"]]
    respond = f"/api/cleaning-swaps/{swap['id']}/respond/"
    assert kamil.post(respond, {"accept": True}, JSON).status_code == 404

    ola.post(respond, {"accept": False}, JSON)
    assert names(duty) == {"Kamil"}
    for person in ("jacek", "kamil"):
        decided = Notification.objects.get(recipient=house[person], event_type="SWAP_DECIDED")
        assert decided.email_sent, person


def test_a_resident_books_a_duty_for_himself_and_may_call_it_off(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
    make_user: Callable[..., User],
) -> None:
    """H6 of stage 10: the booking is in the calendar at once and the others are told."""
    kamil, ola = api(house["kamil"]), api(house["ola"])
    book = url(apartment, "cleaning-bookings/")
    today = timezone.localdate()
    monday = today + timedelta(days=7 - today.weekday())  # ahead: a week over cannot be booked
    body = {
        "week_start": monday.isoformat(),
        "duty_type_id": duties["Łazienka"].pk,
        "assigned_date": (monday + timedelta(days=2)).isoformat(),
    }
    past = {**body, "week_start": WEEK, "assigned_date": None}
    assert kamil.post(book, past, JSON).json()["code"] == "invalid_dates"
    booked = kamil.post(book, body, content_type=JSON)
    assert booked.status_code == 201
    duty = booked.json()
    assert (duty["booked_by_id"], [u["display_name"] for u in duty["users"]]) == (
        house["kamil"].pk,
        ["Kamil"],
    )
    told = Notification.objects.filter(event_type="ACTIVITY")
    assert sorted(told.values_list("recipient__display_name", flat=True)) == ["Jacek", "Ola"]
    assert told.filter(recipient=house["jacek"]).get().title == (
        "Kamil: rezerwacja sprzątania \N{EN DASH} Łazienka"
    )

    tuesday = (monday + timedelta(days=1)).isoformat()
    assert kamil.post(book, {**body, "week_start": tuesday}, JSON).json()["code"] == (
        "not_a_week_start"
    )
    outside = {**body, "assigned_date": (monday + timedelta(days=12)).isoformat()}
    assert kamil.post(book, outside, JSON).json()["code"] == "invalid_dates"
    stranger = api(make_user("obcy@example.com"))
    assert stranger.post(book, body, JSON).status_code == 404

    unbook = f"/api/cleaning-bookings/{duty['id']}/"
    assert ola.delete(unbook).json()["code"] == "not_booker"
    kamil.patch(f"/api/cleaning-assignments/{duty['id']}/status/", {"status": "DONE"}, JSON)
    assert kamil.delete(unbook).json()["code"] == "booking_locked"
    kamil.patch(f"/api/cleaning-assignments/{duty['id']}/status/", {"status": "PENDING"}, JSON)
    Notification.objects.all().delete()
    assert kamil.delete(unbook).status_code == 204
    assert not CleaningTaskAssignment.objects.filter(pk=duty["id"]).exists()
    assert (
        told.filter(recipient=house["jacek"])
        .get()
        .title.startswith("Kamil: odwołana rezerwacja sprzątania")
    )


def test_a_done_duty_is_not_handed_over_and_a_note_edit_keeps_the_swap(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    """Stage 10 review: only an open duty moves (a rejection could not give a done one back);
    the owner's edit ends a waiting swap only when the people change."""
    owner, kamil = api(house["jacek"]), api(house["kamil"])
    kitchen = week_duty(owner, apartment, duties["Kuchnia"], [house["kamil"]])
    kamil.patch(f"/api/cleaning-assignments/{kitchen}/status/", {"status": "DONE"}, JSON)
    body = {"source_assignment_id": kitchen, "target_user_id": house["ola"].pk}
    closed = kamil.post("/api/cleaning-swaps/", body, JSON)
    assert (closed.status_code, closed.json()["code"]) == (409, "duty_closed")

    kamil.patch(f"/api/cleaning-assignments/{kitchen}/status/", {"status": "PENDING"}, JSON)
    swap = kamil.post("/api/cleaning-swaps/", body, JSON).json()
    edit = url(apartment, f"cleaning-assignments/{kitchen}/")
    owner.patch(edit, {"note": "z piekarnikiem", "user_ids": [house["ola"].pk]}, JSON)
    assert CleaningSwapRequest.objects.get(pk=swap["id"]).status == "PENDING"


def test_a_target_who_moves_out_gives_the_duty_back(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    """Stage 10 review: the stay of the target ends before the duty; his waiting swap ends
    (cancelled, not deleted) and the duty returns to the person who handed it over."""
    owner, kamil = api(house["jacek"]), api(house["kamil"])
    kitchen = week_duty(owner, apartment, duties["Kuchnia"], [house["kamil"]])
    body = {"source_assignment_id": kitchen, "target_user_id": house["ola"].pk}
    swap = kamil.post("/api/cleaning-swaps/", body, JSON).json()
    ola_stay = Tenancy.objects.get(apartment=apartment, user=house["ola"])
    archive = url(apartment, f"tenancies/{ola_stay.pk}/archive/")
    assert owner.post(archive, {"end_date": "2026-06-01"}, JSON).status_code == 200
    assert CleaningSwapRequest.objects.get(pk=swap["id"]).status == "CANCELLED"
    assert names(kitchen) == {"Kamil"}


# --- The first day of the week -----------------------------------------------------------------


def _calendar(apartment: Apartment) -> list[tuple[str, str, bool, list[tuple[str, str]]]]:
    """Weeks with their duties: (first day, last day, 'nobody', [(duty, day)])."""
    return [
        (
            f"{slot.week_start:%d.%m}",
            f"{slot.week_end:%d.%m}",
            slot.is_skipped,
            [
                (a.duty_type.name, f"{a.assigned_date:%d.%m}" if a.assigned_date else "")
                for a in slot.assignments.select_related("duty_type")
            ],
        )
        for slot in apartment.cleaning_slots.all()
    ]


def test_another_first_day_moves_the_weeks_and_back(
    apartment: Apartment,
    house: dict[str, User],
    duties: dict[str, CleaningDutyType],
    api: Callable[[User], Client],
) -> None:
    owner = api(house["jacek"])
    slots, week = url(apartment, "cleaning-slots/"), url(apartment, "cleaning-week/")
    first = owner.post(slots, {"week_start": WEEK}, content_type=JSON).json()["id"]
    owner.post(slots, {"week_start": "2026-06-15", "is_skipped": True}, content_type=JSON)
    for name, day in (("Kuchnia", None), ("Łazienka", "2026-06-10"), ("Łazienka", "2026-06-13")):
        body = {
            "duty_type_id": duties[name].pk,
            "assigned_date": day,
            "user_ids": [house["kamil"].pk],
        }
        added = owner.post(f"{slots}{first}/assignments/", body, content_type=JSON)
        assert added.status_code == 201
    before = _calendar(apartment)

    # Saturday: the nearest one, two days earlier. The duty of Saturday 13.06 keeps its date, so
    # it is in the next week now, and somebody cleans in that week
    assert owner.put(week, {"week_starts_on": 5}, content_type=JSON).status_code == 204
    assert _calendar(apartment) == [
        ("06.06", "12.06", False, [("Kuchnia", ""), ("Łazienka", "10.06")]),
        ("13.06", "19.06", False, [("Łazienka", "13.06")]),
    ]
    assert [s.iso_week for s in apartment.cleaning_slots.all()] == [24, 25]
    assert owner.get("/api/auth/me/").json()["apartments"][0]["week_starts_on"] == 5
    for start, status in (("2026-06-20", 201), ("2026-06-22", 400)):
        assert owner.post(slots, {"week_start": start}, JSON).status_code == status

    # Through Thursday and Friday (the other side of Monday) back to where it was
    apartment.cleaning_slots.filter(week_start="2026-06-20").delete()
    for weekday in (3, 4, 6, 0):
        owner.put(week, {"week_starts_on": weekday}, content_type=JSON)
    # Every duty is back; the 'nobody' mark of the week that had one in the meantime is not, and
    # a week added for a duty on the way stays, empty
    assert before[1] == ("15.06", "21.06", True, [])
    assert _calendar(apartment) == [
        ("01.06", "07.06", False, []),
        before[0],
        ("15.06", "21.06", False, []),
    ]
    told = Notification.objects.filter(recipient=house["kamil"], event_type="ACTIVITY")
    move = told.get(title__endswith="sobota")
    assert move.title.startswith("Jacek: inny pierwszy dzień tygodnia sprzątania")

    assert owner.put(week, {"week_starts_on": 7}, content_type=JSON).status_code == 422
    refused = api(house["kamil"]).put(week, {"week_starts_on": 5}, content_type=JSON)
    assert (refused.status_code, refused.json()["code"]) == (403, "manager_required")
