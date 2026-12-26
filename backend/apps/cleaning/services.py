"""Cleaning calendar rules: weeks, assignments, rotation, status, swaps and reminders."""

from datetime import date, datetime, timedelta
from functools import partial
from typing import TYPE_CHECKING, Any

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.dates import WEEKDAYS

from apps.accounts.models import User
from apps.accounts.naming import person_name
from apps.apartments.access import cut_off, get_membership, managed_ids, member_apartments
from apps.apartments.models import Apartment, ApartmentModule
from apps.cleaning.models import (
    CleaningDutyType,
    CleaningScheduleSlot,
    CleaningSwapRequest,
    CleaningTaskAssignment,
)
from apps.core.errors import ApiError
from apps.notifications.models import Notification
from apps.notifications.services import (
    REMINDER_HOUR,
    Reminders,
    last_notified,
    notify,
    notify_members,
)

if TYPE_CHECKING:
    from apps.cleaning.schemas import AssignmentIn, BookingIn, RotationIn, SlotIn, SwapIn

Assignment = CleaningTaskAssignment
Swap = CleaningSwapRequest
Event = Notification.Event
# Words of the ACTIVITY details (G5 of stage 6)
WORDS = {
    "pl": {
        "who": "Kto",
        "when": "Kiedy",
        "weeks": "Tygodnie",
        "moved": "Tygodnie grafiku przesunęły się razem z dyżurami na cały tydzień.",
    },
    "en": {
        "who": "Who",
        "when": "When",
        "weeks": "Weeks",
        "moved": "The weeks of the rota moved together with their whole-week duties.",
    },
}


def _not_found() -> ApiError:
    return ApiError(404, "not_found", "Not found")


def week_of(apartment: Apartment, day: date) -> date:
    """The first day of the cleaning week with ``day`` in it."""
    return day - timedelta(days=(day.weekday() - apartment.week_starts_on) % 7)


def _week_start(apartment: Apartment, day: date) -> date:
    if day != week_of(apartment, day):
        raise ApiError(400, "not_a_week_start", "A cleaning week starts on another day")
    return day


def when(assignment: Assignment) -> str:
    """The day of a day duty, or the week of a whole-week one (dd.mm.yyyy)."""
    if assignment.assigned_date:
        return f"{assignment.assigned_date:%d.%m.%Y}"
    slot = assignment.schedule_slot
    return f"{slot.week_start:%d.%m}-{slot.week_end:%d.%m.%Y}"


# --- Duties ------------------------------------------------------------------------------------


def get_duty(apartment: Apartment, duty_id: int) -> CleaningDutyType:
    duty = apartment.cleaning_duties.filter(pk=duty_id).first()
    if duty is None:
        raise _not_found()
    return duty


def delete_duty(duty: CleaningDutyType) -> None:
    if Assignment.objects.filter(duty_type=duty).exists():
        raise ApiError(409, "duty_in_use", "The duty is in the calendar; deactivate it instead")
    duty.delete()


# --- Weeks and assignments ---------------------------------------------------------------------


def weeks(
    apartment: Apartment, date_from: date | None, date_to: date | None
) -> QuerySet[CleaningScheduleSlot]:
    slots = apartment.cleaning_slots.prefetch_related(
        "assignments__assigned_users", "assignments__duty_type"
    )
    if date_from:
        slots = slots.filter(week_end__gte=date_from)
    if date_to:
        slots = slots.filter(week_start__lte=date_to)
    return slots


def get_slot(apartment: Apartment, slot_id: int) -> CleaningScheduleSlot:
    slot = apartment.cleaning_slots.filter(pk=slot_id).first()
    if slot is None:
        raise _not_found()
    return slot


def _slot(apartment: Apartment, start: date) -> CleaningScheduleSlot:
    iso = (start - timedelta(days=apartment.week_shift)).isocalendar()
    slot, _ = CleaningScheduleSlot.objects.get_or_create(
        apartment=apartment,
        week_start=start,
        defaults={
            "week_end": start + timedelta(days=6),
            "iso_year": iso.year,
            "iso_week": iso.week,
        },
    )
    return slot


@transaction.atomic
def add_slot(apartment: Apartment, data: SlotIn) -> CleaningScheduleSlot:
    apartment = _lock(apartment)
    start = _week_start(apartment, data.week_start)
    if apartment.cleaning_slots.filter(week_start=start).exists():
        raise ApiError(409, "slot_exists", "The week is already in the calendar")
    slot = _slot(apartment, start)
    slot.is_skipped, slot.note = data.is_skipped, data.note
    slot.save()
    return slot


def set_week_start(apartment: Apartment, weekday: int, actor: User) -> None:
    """Another first day of the week (0 = Monday). Every week of the calendar moves, past ones too,
    with its whole-week duties; a duty of a given day keeps its date and goes to the week that has
    it now (a 'nobody' week that gets one loses the mark for good). The move is counted from the
    Monday week, so changing back brings all duties back. The others are told In-App."""
    with transaction.atomic():
        apartment = _lock(apartment)
        before = apartment.week_shift
        apartment.week_starts_on = weekday
        apartment.save(update_fields=["week_starts_on"])
        move = timedelta(days=apartment.week_shift - before)
        if not move:
            return
        slots = list(apartment.cleaning_slots.all())
        for slot in slots:
            slot.week_start += move
            slot.week_end += move
        # Every first day is another weekday than before: no clash with ``one_slot_per_week``
        CleaningScheduleSlot.objects.bulk_update(slots, ["week_start", "week_end"])
        day_duties = Assignment.objects.filter(schedule_slot__apartment=apartment)
        for duty in day_duties.exclude(assigned_date=None).select_related("schedule_slot"):
            start = week_of(apartment, duty.assigned_date or duty.schedule_slot.week_start)
            if start == duty.schedule_slot.week_start:
                continue
            duty.schedule_slot = _slot(apartment, start)
            duty.save(update_fields=["schedule_slot"])
            if duty.schedule_slot.is_skipped:  # not a "nobody" week any more
                duty.schedule_slot.is_skipped = False
                duty.schedule_slot.save(update_fields=["is_skipped"])

    def context(language: str) -> dict[str, str]:
        day = str(WEEKDAYS[weekday])
        words = WORDS.get(language, WORDS["pl"])
        return {"label": day.lower() if language == "pl" else day, "details": words["moved"]}

    notify_members(
        apartment,
        actor,
        "CLEANING_WEEK_START",
        context,
        day=timezone.localdate(),
        action_url=f"/apartments/{apartment.pk}/cleaning",
    )


def update_slot(slot: CleaningScheduleSlot, changes: dict[str, Any]) -> CleaningScheduleSlot:
    if changes.get("is_skipped") and slot.assignments.exists():
        raise ApiError(409, "slot_has_assignments", "Remove the assignments of a 'nobody' week")
    for field, value in changes.items():
        setattr(slot, field, value)
    slot.save(update_fields=list(changes))
    return slot


def week_residents(apartment: Apartment, slot: CleaningScheduleSlot) -> list[User]:
    """People living in the apartment on any day of the week, longest stay first."""
    tenancies = (
        apartment.tenancies.filter(start_date__lte=slot.week_end)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=slot.week_start))
        .select_related("user")
        .order_by("start_date", "id")
    )
    people: dict[int, User] = {}
    for tenancy in tenancies:
        people.setdefault(tenancy.user_id, tenancy.user)
    return list(people.values())


def _people(apartment: Apartment, slot: CleaningScheduleSlot, user_ids: list[int]) -> list[User]:
    living = {u.pk: u for u in week_residents(apartment, slot)}
    missing = [i for i in user_ids if i not in living]
    if missing:
        raise ApiError(400, "not_a_resident", f"Not living here that week: {missing}")
    return [living[i] for i in dict.fromkeys(user_ids)]


def _check_assignment(assignment: Assignment) -> None:
    slot = assignment.schedule_slot
    if slot.is_skipped:
        raise ApiError(409, "slot_skipped", "Nobody cleans in this week")
    day = assignment.assigned_date
    if day is not None and not slot.week_start <= day <= slot.week_end:
        raise ApiError(400, "invalid_dates", "The day must lie in the week")


def add_assignment(slot: CleaningScheduleSlot, data: AssignmentIn, actor: User) -> Assignment:
    apartment = slot.apartment
    assignment = Assignment(
        schedule_slot=slot,
        duty_type=get_duty(apartment, data.duty_type_id),
        assigned_date=data.assigned_date,
        note=data.note,
    )
    _check_assignment(assignment)
    users = _people(apartment, slot, data.user_ids)
    with transaction.atomic():
        assignment.save()
        assignment.assigned_users.set(users)
    _tell(actor, "CLEANING_ASSIGNMENT", assignment)
    return assignment


def get_assignment(apartment: Apartment, assignment_id: int) -> Assignment:
    assignment = (
        Assignment.objects.select_related("schedule_slot", "duty_type")
        .filter(pk=assignment_id, schedule_slot__apartment=apartment)
        .first()
    )
    if assignment is None:
        raise _not_found()
    return assignment


def update_assignment(assignment: Assignment, changes: dict[str, Any], actor: User) -> Assignment:
    """Change a duty; the others are told only when something changed. New people (the
    owner's override, H5 of stage 10) end the waiting swaps of the duty as they are."""
    apartment = assignment.schedule_slot.apartment
    user_ids = changes.pop("user_ids", None)
    before = _state(assignment)
    if "duty_type_id" in changes:
        assignment.duty_type = get_duty(apartment, changes.pop("duty_type_id"))
    for field, value in changes.items():
        setattr(assignment, field, value)
    _check_assignment(assignment)
    with transaction.atomic():
        _lock(apartment)
        assignment.save()
        if user_ids is not None:
            assignment.assigned_users.set(_people(apartment, assignment.schedule_slot, user_ids))
            if _state(assignment)[3] != before[3]:
                Swap.objects.filter(status=Swap.Status.PENDING).filter(
                    Q(source_assignment=assignment) | Q(target_assignment=assignment)
                ).update(status=Swap.Status.CANCELLED, responded_at=timezone.now())
    if _state(assignment) != before:
        _tell(actor, "CLEANING_ASSIGNMENT", assignment)
    return assignment


def delete_assignment(assignment: Assignment) -> None:
    """The owner removes a duty; a waiting swap with it first gives the other duty back."""
    with transaction.atomic():
        _lock(assignment.schedule_slot.apartment)
        _end_swaps(Q(source_assignment=assignment) | Q(target_assignment=assignment))
        assignment.delete()


def delete_slot(slot: CleaningScheduleSlot) -> None:
    with transaction.atomic():
        _lock(slot.apartment)
        duties = list(slot.assignments.all())
        _end_swaps(Q(source_assignment__in=duties) | Q(target_assignment__in=duties))
        slot.delete()


def _lock(apartment: Apartment) -> Apartment:
    """One lock order for every change of the calendar: the apartment row first. Returns the row
    as it is now: its first day of the week may have just changed."""
    return Apartment.objects.select_for_update().get(pk=apartment.pk)


def _state(assignment: Assignment) -> tuple[Any, ...]:
    people = sorted(assignment.assigned_users.values_list("pk", flat=True))
    return (assignment.duty_type_id, assignment.assigned_date, assignment.note, people)


@transaction.atomic
def generate_rotation(
    apartment: Apartment, data: RotationIn, actor: User
) -> list[CleaningScheduleSlot]:
    """Whole-week assignments in turn from ``user_ids`` (default: everybody living here in
    these weeks, longest stay first). Each week takes the next people in line who live here
    that week. Weeks marked 'nobody' and weeks that already have this duty for the whole week
    are left as they are and use no turn."""
    apartment = _lock(apartment)
    start = _week_start(apartment, data.week_start)
    end = start + timedelta(weeks=data.weeks, days=-1)
    duty = get_duty(apartment, data.duty_type_id)
    tenancies = (
        apartment.tenancies.filter(start_date__lte=end)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=start))
        .select_related("user")
        .order_by("start_date", "id")
    )
    living_then = {t.user_id: t.user for t in reversed(tenancies)}
    pool = list(dict.fromkeys(t.user for t in tenancies))
    if data.user_ids:
        missing = [i for i in data.user_ids if i not in living_then]
        if missing:
            raise ApiError(400, "not_a_resident", f"Not living here in these weeks: {missing}")
        pool = [living_then[i] for i in dict.fromkeys(data.user_ids)]
    slots, pointer, created = [], 0, 0
    for k in range(data.weeks):
        slot = _slot(apartment, start + timedelta(weeks=k))
        slots.append(slot)
        taken = slot.assignments.filter(duty_type=duty, assigned_date__isnull=True).exists()
        if slot.is_skipped or taken:
            continue
        living = {u.pk for u in week_residents(apartment, slot)}
        turn: list[User] = []
        for step in range(len(pool)):
            person = pool[(pointer + step) % len(pool)]
            if person.pk in living:
                turn.append(person)
            if len(turn) == data.people_per_week:
                pointer = (pointer + step + 1) % len(pool)
                break
        else:
            raise ApiError(400, "not_enough_people", f"{slot}: fewer people than people_per_week")
        assignment = Assignment.objects.create(schedule_slot=slot, duty_type=duty)
        assignment.assigned_users.set(turn)
        created += 1

    def context(language: str) -> dict[str, str]:
        words = WORDS.get(language, WORDS["pl"])
        return {
            "label": duty.name,
            "details": f"{words['weeks']}: {start:%d.%m.%Y} - {end:%d.%m.%Y}",
        }

    if created:  # every week taken or 'nobody': nothing new to tell
        notify_members(
            apartment,
            actor,
            "CLEANING_ROTATION",
            context,
            day=max(timezone.localdate(), start),
            action_url=f"/apartments/{apartment.pk}/cleaning",
        )
    return slots


@transaction.atomic
def copy_week(apartment: Apartment, week_start: date, actor: User) -> CleaningScheduleSlot:
    """The duties of the week before, a week later and not done yet. Left out: a duty switched
    off, one that this week already has (the same day or the whole week, whoever does it) and
    people who do not live here that week; a duty with nobody left is not copied."""
    apartment = _lock(apartment)
    start = _week_start(apartment, week_start)
    slot = _slot(apartment, start)
    if slot.is_skipped:
        raise ApiError(409, "slot_skipped", "Nobody cleans in this week")
    week = timedelta(weeks=1)
    taken = set(slot.assignments.values_list("duty_type_id", "assigned_date"))
    living = {u.pk for u in week_residents(apartment, slot)}
    before = (
        Assignment.objects.filter(
            schedule_slot__apartment=apartment,
            schedule_slot__week_start=start - week,
            duty_type__is_active=True,
        )
        .select_related("duty_type")
        .prefetch_related("assigned_users")
    )
    copied: list[tuple[Assignment, list[User]]] = []
    for duty in before:
        day = duty.assigned_date + week if duty.assigned_date else None
        people = [u for u in duty.assigned_users.all() if u.pk in living]
        if not people or (duty.duty_type_id, day) in taken:
            continue
        copy = Assignment.objects.create(
            schedule_slot=slot, duty_type=duty.duty_type, assigned_date=day, note=duty.note
        )
        copy.assigned_users.set(people)
        copied.append((copy, people))
    if not copied:
        raise ApiError(409, "nothing_to_copy", "The week before has no duty to copy here")

    def context(language: str) -> dict[str, str]:
        lines = []
        for copy, people in copied:
            day = f" ({copy.assigned_date:%d.%m})" if copy.assigned_date else ""
            who = ", ".join(person_name(u, language) for u in people)
            lines.append(f"{copy.duty_type.name}{day}: {who}")
        return {
            "label": f"{slot.week_start:%d.%m}-{slot.week_end:%d.%m.%Y}",
            "details": "\n".join(lines),
        }

    notify_members(
        apartment,
        actor,
        "CLEANING_ROTATION",
        context,
        day=max(timezone.localdate(), start),
        action_url=f"/apartments/{apartment.pk}/cleaning",
    )
    return slot


# --- Status ------------------------------------------------------------------------------------


def member_assignment(user: User, assignment_id: int) -> tuple[Assignment, bool]:
    """An assignment of an apartment the user belongs to, and whether he may edit the rota."""
    assignment = (
        Assignment.objects.select_related("schedule_slot__apartment", "duty_type")
        .filter(pk=assignment_id)
        .first()
    )
    if assignment is None:
        raise _not_found()
    membership = get_membership(user, assignment.schedule_slot.apartment_id)
    return assignment, membership.can_manage(ApartmentModule.CLEANING)


def set_status(user: User, assignment_id: int, status: str) -> Assignment:
    """The assigned people (or a manager) tick a duty off; the others are told In-App."""
    assignment, manages = member_assignment(user, assignment_id)
    with transaction.atomic():
        _lock(assignment.schedule_slot.apartment)
        if not manages and not assignment.assigned_users.filter(pk=user.pk).exists():
            raise ApiError(403, "not_assigned", "Only the assigned people can change this duty")
        changed = assignment.status != status
        assignment.status = status
        done = status == Assignment.Status.DONE
        assignment.completed_by = user if done else None
        assignment.completed_at = timezone.now() if done else None
        assignment.save(update_fields=["status", "completed_by", "completed_at"])
    if changed:
        kinds: dict[str, str] = {
            Assignment.Status.DONE: "CLEANING_DONE",
            Assignment.Status.SKIPPED: "CLEANING_SKIPPED",
        }
        _tell(user, kinds.get(status, "CLEANING_UNDONE"), assignment)
    return assignment


def _tell(actor: User, kind: str, assignment: Assignment, subject: User | None = None) -> None:
    """``ACTIVITY`` about one duty of the calendar (G5 of stage 6), to the people living here
    in its week (a newcomer hears about his first duty) or today, whichever is later; not to
    ``subject``, who has a notice of his own."""
    slot = assignment.schedule_slot
    apartment = slot.apartment
    people = list(assignment.assigned_users.all())

    def context(language: str) -> dict[str, str]:
        words = WORDS.get(language, WORDS["pl"])
        details = f"{words['when']}: {when(assignment)}"
        names = ", ".join(person_name(u, language) for u in people)
        return {
            "label": assignment.duty_type.name,
            "details": f"{details}\n{words['who']}: {names}",
        }

    notify_members(
        apartment,
        actor,
        kind,
        context,
        day=max(timezone.localdate(), slot.week_start),
        related=assignment,
        action_url=f"/apartments/{apartment.pk}/cleaning",
        subject=subject,
    )


# --- Swaps -------------------------------------------------------------------------------------


def swaps_of(user: User) -> QuerySet[Swap]:
    """The user's swaps (asked, asked about, his duty handed over) and every swap of the
    apartments whose rota he manages, in the apartments he still has access to (not after a
    cut-off)."""
    return (
        Swap.objects.filter(
            Q(requester=user)
            | Q(target_user=user)
            | Q(from_user=user)
            | Q(apartment__in=managed_ids(user, ApartmentModule.CLEANING))
        )
        .filter(apartment__in=member_apartments(user))
        .select_related(
            "requester",
            "from_user",
            "target_user",
            "source_assignment__duty_type",
            "source_assignment__schedule_slot",
        )
    )


# --- Bookings (H6 of stage 10) -----------------------------------------------------------------


def book(user: User, apartment_id: int, data: BookingIn) -> Assignment:
    """A resident takes a duty for himself; the calendar has it at once, the others are told.
    Not a duty out of use, not a week that is over."""
    apartment = get_membership(user, apartment_id).apartment
    duty = get_duty(apartment, data.duty_type_id)
    if not duty.is_active:
        raise ApiError(400, "duty_inactive", "The duty is not in use")
    with transaction.atomic():
        apartment = _lock(apartment)
        start = _week_start(apartment, data.week_start)
        if start + timedelta(days=6) < timezone.localdate():
            raise ApiError(400, "invalid_dates", "The week is over")
        slot = _slot(apartment, start)
        assignment = Assignment(
            schedule_slot=slot,
            duty_type=duty,
            assigned_date=data.assigned_date,
            note=data.note,
            booked_by=user,
        )
        _check_assignment(assignment)
        people = _people(apartment, slot, [user.pk])
        assignment.save()
        assignment.assigned_users.set(people)
    _tell(user, "CLEANING_BOOKED", assignment)
    return assignment


def unbook(user: User, assignment_id: int) -> None:
    """The author calls his booking off while it is not ticked off and only his."""
    assignment, _ = member_assignment(user, assignment_id)
    with transaction.atomic():
        _lock(assignment.schedule_slot.apartment)
        if assignment.booked_by_id != user.pk:
            raise ApiError(403, "not_booker", "Only the person who booked can call it off")
        people = list(assignment.assigned_users.values_list("pk", flat=True))
        if assignment.status != Assignment.Status.PENDING or people != [user.pk]:
            raise ApiError(409, "booking_locked", "The duty is done or shared: ask the owner")
        _tell(user, "CLEANING_UNBOOKED", assignment)  # before the duty goes: its details
        _end_swaps(Q(source_assignment=assignment) | Q(target_assignment=assignment))
        assignment.delete()


# --- Swaps (H4, H5 of stage 10) ----------------------------------------------------------------


def request_swap(user: User, data: SwapIn) -> Swap:
    """Hand a duty to a co-resident (optionally for one of his): the calendar takes it at once,
    he confirms or rejects (the rejection brings the previous people back). A manager may hand
    over the duty of an assigned person (``from_user_id``) with a note. Only duties not ticked
    off yet (``duty_closed``); everything is checked under the apartment lock."""
    source, manages = member_assignment(user, data.source_assignment_id)
    apartment = source.schedule_slot.apartment
    with transaction.atomic():
        _lock(apartment)
        source.refresh_from_db(fields=["status"])
        giver = user
        if data.from_user_id is not None and data.from_user_id != user.pk:
            if not manages:
                raise ApiError(403, "not_assigned", "You can swap only your own duty")
            if data.target_assignment_id is not None:
                raise ApiError(400, "invalid_target", "A manager's request has no duty in return")
            giver = _people(apartment, source.schedule_slot, [data.from_user_id])[0]
        if not source.assigned_users.filter(pk=giver.pk).exists():
            if giver == user:
                raise ApiError(403, "not_assigned", "You can swap only your own duty")
            raise ApiError(400, "giver_not_assigned", "The person does not have this duty")
        if (
            data.target_user_id == giver.pk
            or source.assigned_users.filter(pk=data.target_user_id).exists()
        ):
            raise ApiError(400, "invalid_target", "The person already has this duty")
        target = _people(apartment, source.schedule_slot, [data.target_user_id])[0]
        # Nobody could confirm; a manager edits the duty instead
        if not target.has_account or target.pk in cut_off(apartment):
            raise ApiError(400, "invalid_target", "The person has no account to answer with")
        offer = None
        if data.target_assignment_id is not None:
            offer = get_assignment(apartment, data.target_assignment_id)
            _people(apartment, offer.schedule_slot, [giver.pk])  # he must live here then too
            if not _swappable(source, giver, target) or not _swappable(offer, target, giver):
                raise ApiError(400, "invalid_target", "The offered duty is not the target's alone")
        duties = [source] + ([offer] if offer else [])
        if any(d.status != Assignment.Status.PENDING for d in duties):
            raise ApiError(409, "duty_closed", "Only a duty not ticked off can be handed over")
        pending = Swap.objects.filter(status=Swap.Status.PENDING).filter(
            Q(source_assignment__in=duties) | Q(target_assignment__in=duties)
        )
        if pending.exists():
            raise ApiError(409, "swap_pending", "A swap of this duty is already waiting")
        swap = Swap.objects.create(
            apartment=apartment,
            requester=user,
            from_user=giver,
            target_user=target,
            source_assignment=source,
            target_assignment=offer,
            message=data.message,
            applied_at=timezone.now(),
        )
        _move(source, giver, target)
        if offer is not None:
            _move(offer, target, giver)
    notify(
        target,
        Event.SWAP_REQUESTED,
        lambda language: {
            "requester": user.display_name,
            "giver": person_name(giver, language),
            "by_owner": giver != user,
            "duty": source.duty_type.name,
            "when": when(source),
            "offer": f"{offer.duty_type.name} ({when(offer)})" if offer else "",
            "message": data.message,
        },
        apartment=apartment,
        related=swap,
        action_url=f"/apartments/{apartment.pk}/cleaning",
        email=True,
    )
    # The others see the new calendar at once; the target has his own notice
    _tell(user, "SWAP_APPLIED", source, subject=target)
    return swap


def _move(assignment: Assignment, giver: User, taker: User) -> None:
    assignment.assigned_users.remove(giver)
    assignment.assigned_users.add(taker)


def _swappable(assignment: Assignment, giver: User, taker: User) -> bool:
    """The giver has the duty and the taker not yet."""
    people = set(assignment.assigned_users.values_list("pk", flat=True))
    return giver.pk in people and taker.pk not in people


def _revert(swap: Swap) -> bool:
    """The duties back to the people before the swap, if they are still as the swap left them
    and not ticked off (the owner's later change or a done duty stays)."""
    giver, target = swap.giver, swap.target_user
    source, offer = swap.source_assignment, swap.target_assignment
    source.refresh_from_db(fields=["status"])
    if offer is not None:
        offer.refresh_from_db(fields=["status"])
    untouched = (
        source.status == Assignment.Status.PENDING
        and _swappable(source, target, giver)
        and (
            offer is None
            or (offer.status == Assignment.Status.PENDING and _swappable(offer, giver, target))
        )
    )
    if untouched:
        _move(source, target, giver)
        if offer is not None:
            _move(offer, giver, target)
    return untouched


def _end_swaps(which: Q, keep_for: User | None = None) -> None:
    """Waiting swaps end (``CANCELLED``): those already in the calendar go back first, unless
    ``keep_for`` is the person who handed the duty over (leaving: the target keeps it)."""
    now = timezone.now()
    for swap in Swap.objects.filter(which, status=Swap.Status.PENDING).select_related(
        "requester", "from_user", "target_user", "source_assignment", "target_assignment"
    ):
        if swap.applied_at is not None and (keep_for is None or swap.giver != keep_for):
            _revert(swap)
        swap.status, swap.responded_at = Swap.Status.CANCELLED, now
        swap.save(update_fields=["status", "responded_at"])


def end_swaps_of(user: User, apartment: Apartment | None = None, after: date | None = None) -> None:
    """The person leaves (moves out, is cut off, deletes the account): his waiting swaps end
    (only of duties after ``after``, when given). A duty handed to him goes back to the giver;
    one he handed over stays with the target."""
    which = Q(requester=user) | Q(target_user=user) | Q(from_user=user)
    if apartment is not None:
        which &= Q(apartment=apartment)
    if after is not None:
        which &= _later("source_assignment", after) | _later("target_assignment", after)
    _end_swaps(which, keep_for=user)


def _later(duty: str, end: date) -> Q:
    """The duty (``source_assignment`` / ``target_assignment``) lies after ``end``."""
    return Q(**{f"{duty}__assigned_date__gt": end}) | Q(
        **{f"{duty}__assigned_date__isnull": True, f"{duty}__schedule_slot__week_start__gt": end}
    )


def _get_swap(user: User, swap_id: int) -> Swap:
    swap = (
        Swap.objects.select_related(
            "apartment__owner",
            "requester",
            "from_user",
            "target_user",
            "source_assignment__duty_type",
            "source_assignment__schedule_slot",
            "target_assignment",
        )
        .filter(pk=swap_id)
        .first()
    )
    if swap is None or user.pk not in (swap.requester_id, swap.target_user_id):
        raise _not_found()
    get_membership(user, swap.apartment_id)
    return swap


def cancel(user: User, swap_id: int) -> Swap:
    """The requester withdraws a waiting swap; the calendar goes back (``_revert``) and the
    target, who was told the duty is his, learns it by e-mail too."""
    swap = _get_swap(user, swap_id)
    if user.pk != swap.requester_id:
        raise ApiError(403, "not_requester", "Only the asking person can withdraw the swap")
    reverted = False
    with transaction.atomic():
        _lock(swap.apartment)
        locked = Swap.objects.select_for_update().get(pk=swap.pk)
        if locked.status != Swap.Status.PENDING:
            raise ApiError(409, "swap_closed", "The swap has already been decided")
        if swap.applied_at is not None:
            reverted = _revert(swap)
        swap.status = Swap.Status.CANCELLED
        swap.responded_at = timezone.now()
        swap.save(update_fields=["status", "responded_at"])
    source = swap.source_assignment
    notify(
        swap.target_user,
        Event.SWAP_DECIDED,
        {
            "withdrawn": True,
            "requester": user.display_name,
            "applied": swap.applied_at is not None,
            "reverted": reverted,
            "duty": source.duty_type.name,
            "when": when(source),
        },
        apartment=swap.apartment,
        related=swap,
        action_url=f"/apartments/{swap.apartment_id}/cleaning",
        email=True,
    )
    _tell(user, "SWAP_CANCELLED", source, subject=swap.target_user)
    return swap


def respond(user: User, swap_id: int, accept: bool) -> Swap:
    """Only the target decides. A swap already in the calendar: acceptance keeps it, rejection
    brings the previous people back. An older request (before stage 10): acceptance swaps the
    people, unless the duties changed in the meantime (``swap_stale``, cancelled instead)."""
    swap = _get_swap(user, swap_id)
    if user.pk != swap.target_user_id:
        raise ApiError(403, "not_target", "Only the asked person decides")
    source, offer = swap.source_assignment, swap.target_assignment
    giver = swap.giver
    stale = reverted = False
    with transaction.atomic():
        _lock(swap.apartment)
        locked = Swap.objects.select_for_update().get(pk=swap.pk)
        if locked.status != Swap.Status.PENDING:
            raise ApiError(409, "swap_closed", "The swap has already been decided")
        if swap.applied_at is None:
            stale = accept and not (
                _swappable(source, giver, swap.target_user)
                and (offer is None or _swappable(offer, swap.target_user, giver))
            )
            if accept and not stale:
                _move(source, giver, swap.target_user)
                if offer is not None:
                    _move(offer, swap.target_user, giver)
        elif not accept:
            reverted = _revert(swap)
        if stale:
            swap.status = Swap.Status.CANCELLED
        else:
            swap.status = Swap.Status.ACCEPTED if accept else Swap.Status.REJECTED
        swap.responded_at = timezone.now()
        swap.save()
    if stale:
        raise ApiError(409, "swap_stale", "The duties changed since the request; it is cancelled")
    context = {
        "target": user.display_name,
        "accepted": accept,
        "applied": swap.applied_at is not None,
        "reverted": reverted,
        "duty": source.duty_type.name,
        "when": when(source),
    }
    url = f"/apartments/{swap.apartment_id}/cleaning"
    told = {swap.target_user_id}
    # The requester, and the person whose duty it was (the owner's request): by e-mail too
    for person in (swap.requester, giver):
        if person.pk not in told:
            told.add(person.pk)
            notify(
                person,
                Event.SWAP_DECIDED,
                context,
                apartment=swap.apartment,
                related=swap,
                action_url=url,
                email=True,
            )
    owner = swap.apartment.owner
    if owner.pk not in told:
        notify(
            owner,
            Event.SWAP_DECIDED,
            context,
            apartment=swap.apartment,
            related=swap,
            action_url=url,
        )
    return swap


# --- Reminders ---------------------------------------------------------------------------------


def remind(now: datetime, run: Reminders) -> None:
    """The evening before a week starts (from 18:00): its plan; from 08:00: the duties of the day.
    Each (person, week or duty) once, a week that moved again; one failing week or duty does not
    stop the others."""
    local = timezone.localtime(now)
    today = local.date()
    if local.hour >= 18:
        tomorrow = today + timedelta(days=1)
        for slot in CleaningScheduleSlot.objects.filter(
            week_start=tomorrow, is_skipped=False, apartment__owner__demo=None
        ):
            run.attempt(f"cleaning week {slot.pk}", partial(_week_plan, slot, now))
    if local.hour >= REMINDER_HOUR:
        day_duties = (
            Assignment.objects.filter(
                assigned_date=today,
                status=Assignment.Status.PENDING,
                schedule_slot__is_skipped=False,
                schedule_slot__apartment__owner__demo=None,
            )
            .select_related("duty_type", "schedule_slot__apartment")
            .prefetch_related("assigned_users")
        )
        for assignment in day_duties:
            run.attempt(f"cleaning duty {assignment.pk}", partial(_day_duty, assignment, now))


def _week_plan(slot: CleaningScheduleSlot, now: datetime) -> int:
    duties: dict[int, tuple[User, list[str]]] = {}
    for assignment in (
        slot.assignments.filter(status=Assignment.Status.PENDING)
        .select_related("duty_type")
        .prefetch_related("assigned_users")
    ):
        label = assignment.duty_type.name
        if assignment.assigned_date:
            label += f" ({assignment.assigned_date:%d.%m})"
        for person in assignment.assigned_users.all():
            duties.setdefault(person.pk, (person, []))[1].append(label)
    sent = 0
    if not slot.apartment.uses(ApartmentModule.CLEANING):
        return 0
    # Another first day of the week may move a week away from the stay of a person, or to other
    # days than in the plan sent on an earlier evening
    living = {u.pk for u in week_residents(slot.apartment, slot)} - cut_off(slot.apartment)
    for person, labels in duties.values():
        last = last_notified(person, Event.CLEANING_WEEK, slot)
        told = last is not None and timezone.localdate(last) >= timezone.localdate(now)
        if person.pk in living and not told:
            context = {
                "week_start": slot.week_start,
                "week_end": slot.week_end,
                "duties": ", ".join(labels),
            }
            notify(
                person,
                Event.CLEANING_WEEK,
                context,
                apartment=slot.apartment,
                related=slot,
                action_url=f"/apartments/{slot.apartment_id}/cleaning",
                email=True,
                now=now,
            )
            sent += 1
    return sent


def _day_duty(assignment: Assignment, now: datetime) -> int:
    apartment = assignment.schedule_slot.apartment
    if not apartment.uses(ApartmentModule.CLEANING):
        return 0
    sent = 0
    gone = cut_off(apartment)
    for person in assignment.assigned_users.all():
        if person.pk not in gone and last_notified(person, Event.CLEANING_DAY, assignment) is None:
            notify(
                person,
                Event.CLEANING_DAY,
                {"duty": assignment.duty_type.name, "day": timezone.localdate(now)},
                apartment=apartment,
                related=assignment,
                action_url=f"/apartments/{apartment.pk}/cleaning",
                email=True,
                now=now,
            )
            sent += 1
    return sent
