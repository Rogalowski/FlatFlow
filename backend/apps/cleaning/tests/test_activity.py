"""The others hear In-App about changes of the calendar and the residents (G5 of stage 6)."""

from collections.abc import Callable
from datetime import date, timedelta

from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.cleaning.models import CleaningDutyType
from apps.notifications.models import Notification

JSON = "application/json"


def told() -> list[tuple[str, str, str]]:
    return [
        (n.recipient.display_name, n.title, n.body)
        for n in Notification.objects.filter(event_type="ACTIVITY").order_by("id")
    ]


def test_calendar_changes_are_told_to_the_others(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    kamil = make_user("kamil@example.com", "Kamil")
    ola = make_user("ola@example.com", "Ola", language="en")
    for person, room in ((owner, rooms[0]), (kamil, rooms[1]), (ola, rooms[2])):
        make_tenancy(person, room)
    bathroom = CleaningDutyType.objects.create(apartment=apartment, name="Łazienka")
    jacek = api(owner)
    rota = jacek.post(
        f"/api/apartments/{apartment.pk}/cleaning-slots/generate-rotation/",
        {"duty_type_id": bathroom.pk, "week_start": "2026-06-08", "weeks": 2},
        content_type=JSON,
    )
    assert rota.status_code == 201, rota.json()
    assert told() == [
        (
            "Kamil",
            "Jacek: nowy grafik sprzątania \N{EN DASH} Łazienka",
            "Tygodnie: 08.06.2026 - 21.06.2026",
        ),
        ("Ola", "Jacek: new cleaning rota \N{EN DASH} Łazienka", "Weeks: 08.06.2026 - 21.06.2026"),
    ]
    Notification.objects.all().delete()

    first = rota.json()[0]["assignments"][0]
    doer = User.objects.get(pk=first["users"][0]["id"])
    status = f"/api/cleaning-assignments/{first['id']}/status/"
    assert api(doer).patch(status, {"status": "DONE"}, content_type=JSON).status_code == 200
    api(doer).patch(status, {"status": "DONE"}, content_type=JSON)  # no change: nobody told
    others = {"Jacek", "Kamil", "Ola"} - {doer.display_name}
    assert {name for name, _, _ in told()} == others
    assert all(doer.display_name in title for _, title, _ in told())
    assert all(body.endswith(f"{doer.display_name}") for _, _, body in told())


def test_moving_in_and_out_is_told_without_the_rent(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    kamil = make_user("kamil@example.com", "Kamil")
    stay = make_tenancy(kamil, rooms[1])
    jacek = api(owner)
    created = jacek.post(
        f"/api/apartments/{apartment.pk}/tenancies/",
        {
            "room_id": rooms[2].pk,
            "email": "ola@example.com",
            "display_name": "Ola",
            "last_name": "Lis",
            "phone": "+48600100200",
            "start_date": "2026-01-15",
            "monthly_rent": "900.00",
            "send_invite": False,
        },
        content_type=JSON,
    )
    assert created.status_code == 201, created.json()
    assert told() == [
        ("Kamil", "Jacek: nowy mieszkaniec \N{EN DASH} Ola", "Pokój: Pokój 3\nOd: 15.01.2026")
    ]
    Notification.objects.all().delete()

    jacek.post(
        f"/api/apartments/{apartment.pk}/tenancies/{stay.pk}/archive/",
        {"end_date": date(2026, 12, 31).isoformat()},
        content_type=JSON,
    )
    assert told() == [
        ("Ola", "Jacek: wyprowadzka \N{EN DASH} Kamil", "Pokój: Pokój 2\nDo: 31.12.2026")
    ]
    assert "900" not in Notification.objects.get().body


def test_assignment_changes_undo_and_a_withdrawn_swap(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    kamil = make_user("kamil@example.com", "Kamil")
    ola = make_user("ola@example.com", "Ola")
    for person, room in ((owner, rooms[0]), (kamil, rooms[1]), (ola, rooms[2])):
        make_tenancy(person, room)
    kitchen = CleaningDutyType.objects.create(apartment=apartment, name="Kuchnia")
    jacek = api(owner)
    base = f"/api/apartments/{apartment.pk}"
    slot = jacek.post(f"{base}/cleaning-slots/", {"week_start": "2026-06-08"}, JSON).json()
    duty = jacek.post(
        f"{base}/cleaning-slots/{slot['id']}/assignments/",
        {"duty_type_id": kitchen.pk, "user_ids": [kamil.pk]},
        JSON,
    ).json()
    assert {name for name, _, _ in told()} == {"Kamil", "Ola"}
    assert told()[0][1] == "Jacek: zmiana w grafiku sprzątania \N{EN DASH} Kuchnia"
    assert told()[0][2] == "Kiedy: 08.06-14.06.2026\nKto: Kamil"
    Notification.objects.all().delete()

    url = f"{base}/cleaning-assignments/{duty['id']}/"
    jacek.patch(url, {"user_ids": [kamil.pk]}, JSON)  # the same people: nothing to tell
    assert told() == []
    jacek.patch(url, {"user_ids": [ola.pk]}, JSON)
    assert sorted(n for n, _, b in told() if b.endswith("Kto: Ola")) == ["Kamil", "Ola"]
    Notification.objects.all().delete()

    status = f"/api/cleaning-assignments/{duty['id']}/status/"
    for value in ("DONE", "PENDING", "SKIPPED"):
        api(ola).patch(status, {"status": value}, JSON)
    titles = [t for name, t, _ in told() if name == "Kamil"]
    assert titles == [
        "Ola: posprzątane \N{EN DASH} Kuchnia",
        "Ola: cofnięte „zrobione” \N{EN DASH} Kuchnia",
        "Ola: dyżur pominięty \N{EN DASH} Kuchnia",
    ]
    api(ola).patch(status, {"status": "PENDING"}, JSON)  # only an open duty is handed over
    Notification.objects.all().delete()

    swap = (
        api(ola)
        .post(
            "/api/cleaning-swaps/",
            {"source_assignment_id": duty["id"], "target_user_id": kamil.pk},
            JSON,
        )
        .json()
    )
    Notification.objects.filter(event_type="ACTIVITY").delete()
    api(ola).post(f"/api/cleaning-swaps/{swap['id']}/cancel/")
    assert [t for name, t, _ in told() if name == "Jacek"] == [
        "Ola: wycofana prośba o zamianę \N{EN DASH} Kuchnia"
    ]
    # Kamil, who was told the duty is his, gets the withdrawal by e-mail instead
    assert [t for name, t, _ in told() if name == "Kamil"] == []
    withdrawn = Notification.objects.get(recipient=kamil, event_type="SWAP_DECIDED")
    assert (withdrawn.title, withdrawn.email_sent) == ("Zamiana sprzątania wycofana", True)


def test_a_rotation_that_adds_nothing_is_not_told(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    make_tenancy(owner, rooms[0])
    make_tenancy(make_user("kamil@example.com", "Kamil"), rooms[1])
    duty = CleaningDutyType.objects.create(apartment=apartment, name="Łazienka")
    url = f"/api/apartments/{apartment.pk}/cleaning-slots/generate-rotation/"
    body = {"duty_type_id": duty.pk, "week_start": "2026-06-08", "weeks": 1}
    api(owner).post(url, body, JSON)
    Notification.objects.all().delete()
    assert api(owner).post(url, body, JSON).status_code == 201  # the week is taken already
    assert told() == []


def test_handover_and_cut_off_people(
    apartment: Apartment,
    rooms: list[Room],
    owner: User,
    make_user: Callable[..., User],
    make_tenancy: Callable[..., Tenancy],
    api: Callable[[User], Client],
) -> None:
    """A handover tells about both stays; a later move-in is not shown to co-tenants yet (they
    do not see future stays); a cut-off former tenant hears nothing (``access_revoked``)."""
    kamil = make_user("kamil@example.com", "Kamil")
    leaving = make_tenancy(kamil, rooms[1])
    cut = make_user("cut@example.com", "Cut")
    make_tenancy(cut, rooms[2], end=date(2027, 3, 31), status=Tenancy.Status.ARCHIVED)
    Tenancy.objects.filter(user=cut).update(access_revoked=True)
    ola = make_user("ola@example.com", "Ola")
    make_tenancy(ola, rooms[2])
    jacek = api(owner)
    base = f"/api/apartments/{apartment.pk}/tenancies/"
    today = timezone.localdate()
    response = jacek.post(
        f"{base}{leaving.pk}/replace/",
        {
            "end_date": today.isoformat(),
            "start_date": today.isoformat(),
            "email": "nowy@example.com",
            "display_name": "Nowy",
            "last_name": "Nowak",
            "phone": "+48600100200",
            "send_invite": False,
        },
        content_type=JSON,
    )
    assert response.status_code == 201, response.json()
    assert sorted(t for n, t, _ in told() if n == "Ola") == [
        "Jacek: nowy mieszkaniec \N{EN DASH} Nowy",
        "Jacek: wyprowadzka \N{EN DASH} Kamil",
    ]
    assert not Notification.objects.filter(recipient=cut).exists()
    Notification.objects.all().delete()

    later = {
        "room_id": rooms[0].pk,
        "email": "pozniej@example.com",
        "display_name": "Później",
        "last_name": "Późny",
        "phone": "+48600100201",
        "start_date": (today + timedelta(days=400)).isoformat(),
        "send_invite": False,
    }
    assert jacek.post(base, later, content_type=JSON).status_code == 201
    assert told() == []
