"""Cleaning calendar rules: weeks, assignments, rotation, status, swaps and reminders."""

from datetime import date, datetime, timedelta
from functools import partial
from typing import TYPE_CHECKING, Any

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.access import get_membership
from apps.apartments.models import Apartment
from apps.cleaning.models import (
    CleaningDutyType,
    CleaningScheduleSlot,
    CleaningSwapRequest,
    CleaningTaskAssignment,
)
from apps.core.errors import ApiError
from apps.notifications.models import Notification
from apps.notifications.services import REMINDER_HOUR, Reminders, last_notified, notify

if TYPE_CHECKING:
    from apps.cleaning.schemas import AssignmentIn, RotationIn, SlotIn, SwapIn

Assignment = CleaningTaskAssignment
Swap = CleaningSwapRequest
Event = Notification.Event


def _not_found() -> ApiError:
    return ApiError(404, "not_found", "Not found")


def _monday(day: date) -> date:
    if day.weekday() != 0:
        raise ApiError(400, "not_a_monday", "A cleaning week starts on a Monday")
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


def _slot(apartment: Apartment, monday: date) -> CleaningScheduleSlot:
    iso = monday.isocalendar()
    slot, _ = CleaningScheduleSlot.objects.get_or_create(
        apartment=apartment,
        week_start=monday,
        defaults={
            "week_end": monday + timedelta(days=6),
            "iso_year": iso.year,
            "iso_week": iso.week,
        },
    )
    return slot


def add_slot(apartment: Apartment, data: "SlotIn") -> CleaningScheduleSlot:
    monday = _monday(data.week_start)
    if apartment.cleaning_slots.filter(week_start=monday).exists():
        raise ApiError(409, "slot_exists", "The week is already in the calendar")
    slot = _slot(apartment, monday)
    slot.is_skipped, slot.note = data.is_skipped, data.note
    slot.save()
    return slot


def update_slot(slot: CleaningScheduleSlot, changes: dict[str, Any]) -> CleaningScheduleSlot:
    if changes.get("is_skipped") and slot.assignments.exists():
        raise ApiError(409, "slot_has_assignments", "Remove the assignments of a 'nobody' week")
    for field, value in changes.items():
        setattr(slot, field, value)
    slot.save()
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


def add_assignment(slot: CleaningScheduleSlot, data: "AssignmentIn") -> Assignment:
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


def update_assignment(assignment: Assignment, changes: dict[str, Any]) -> Assignment:
    apartment = assignment.schedule_slot.apartment
    user_ids = changes.pop("user_ids", None)
    if "duty_type_id" in changes:
        assignment.duty_type = get_duty(apartment, changes.pop("duty_type_id"))
    for field, value in changes.items():
        setattr(assignment, field, value)
    _check_assignment(assignment)
    with transaction.atomic():
        assignment.save()
        if user_ids is not None:
            assignment.assigned_users.set(_people(apartment, assignment.schedule_slot, user_ids))
    return assignment


def generate_rotation(apartment: Apartment, data: "RotationIn") -> list[CleaningScheduleSlot]:
    """Whole-week assignments in turn from ``user_ids`` (default: everybody living here in
    these weeks, longest stay first). Each week takes the next people in line who live here
    that week. Weeks marked 'nobody' and weeks that already have this duty for the whole week
    are left as they are and use no turn."""
    start = _monday(data.week_start)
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
    with transaction.atomic():
        slots, pointer = [], 0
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
                raise ApiError(
                    400, "not_enough_people", f"{slot}: fewer people than people_per_week"
                )
            assignment = Assignment.objects.create(schedule_slot=slot, duty_type=duty)
            assignment.assigned_users.set(turn)
    return slots


# --- Status ------------------------------------------------------------------------------------


def member_assignment(user: User, assignment_id: int) -> tuple[Assignment, bool]:
    """An assignment of an apartment the user belongs to, and whether he is its owner."""
    assignment = (
        Assignment.objects.select_related("schedule_slot__apartment", "duty_type")
        .filter(pk=assignment_id)
        .first()
    )
    if assignment is None:
        raise _not_found()
    membership = get_membership(user, assignment.schedule_slot.apartment_id)
    return assignment, membership.is_owner


def set_status(user: User, assignment_id: int, status: str) -> Assignment:
    """The assigned people (or the owner) tick a duty off."""
    assignment, is_owner = member_assignment(user, assignment_id)
    if not is_owner and not assignment.assigned_users.filter(pk=user.pk).exists():
        raise ApiError(403, "not_assigned", "Only the assigned people can change this duty")
    assignment.status = status
    done = status == Assignment.Status.DONE
    assignment.completed_by = user if done else None
    assignment.completed_at = timezone.now() if done else None
    assignment.save()
    return assignment


# --- Swaps -------------------------------------------------------------------------------------


def swaps_of(user: User) -> QuerySet[Swap]:
    return Swap.objects.filter(Q(requester=user) | Q(target_user=user)).select_related(
        "requester", "target_user"
    )


def request_swap(user: User, data: "SwapIn") -> Swap:
    """Ask a co-resident to take over a duty (optionally for one of his); he decides."""
    source, _ = member_assignment(user, data.source_assignment_id)
    apartment = source.schedule_slot.apartment
    if not source.assigned_users.filter(pk=user.pk).exists():
        raise ApiError(403, "not_assigned", "You can swap only your own duty")
    if (
        data.target_user_id == user.pk
        or source.assigned_users.filter(pk=data.target_user_id).exists()
    ):
        raise ApiError(400, "invalid_target", "The person already has this duty")
    target = _people(apartment, source.schedule_slot, [data.target_user_id])[0]
    offer = None
    if data.target_assignment_id is not None:
        offer = get_assignment(apartment, data.target_assignment_id)
        _people(apartment, offer.schedule_slot, [user.pk])  # he must live here that week too
        if not _swappable(source, user, target) or not _swappable(offer, target, user):
            raise ApiError(400, "invalid_target", "The offered duty is not the target's alone")
    with transaction.atomic():
        Apartment.objects.select_for_update().filter(pk=apartment.pk).first()
        duties = [source] + ([offer] if offer else [])
        pending = Swap.objects.filter(status=Swap.Status.PENDING).filter(
            Q(source_assignment__in=duties) | Q(target_assignment__in=duties)
        )
        if pending.exists():
            raise ApiError(409, "swap_pending", "A swap of this duty is already waiting")
        swap = Swap.objects.create(
            apartment=apartment,
            requester=user,
            target_user=target,
            source_assignment=source,
            target_assignment=offer,
            message=data.message,
        )
    notify(
        target,
        Event.SWAP_REQUESTED,
        {
            "requester": user.display_name,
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
    return swap


def _swappable(assignment: Assignment, giver: User, taker: User) -> bool:
    """The giver has the duty and the taker not yet."""
    people = set(assignment.assigned_users.values_list("pk", flat=True))
    return giver.pk in people and taker.pk not in people


def _get_swap(user: User, swap_id: int) -> Swap:
    swap = (
        Swap.objects.select_related(
            "apartment__owner",
            "requester",
            "target_user",
            "source_assignment__duty_type",
            "source_assignment__schedule_slot",
        )
        .filter(pk=swap_id)
        .first()
    )
    if swap is None or user.pk not in (swap.requester_id, swap.target_user_id):
        raise _not_found()
    get_membership(user, swap.apartment_id)
    return swap


def cancel(user: User, swap_id: int) -> Swap:
    """The requester withdraws a waiting swap."""
    swap = _get_swap(user, swap_id)
    if user.pk != swap.requester_id:
        raise ApiError(403, "not_requester", "Only the asking person can withdraw the swap")
    updated = Swap.objects.filter(pk=swap.pk, status=Swap.Status.PENDING).update(
        status=Swap.Status.CANCELLED, responded_at=timezone.now()
    )
    if not updated:
        raise ApiError(409, "swap_closed", "The swap has already been decided")
    swap.refresh_from_db()
    return swap


def respond(user: User, swap_id: int, accept: bool) -> Swap:
    """Only the target decides; acceptance swaps the people in the assignments. A swap whose
    duties changed in the meantime (``swap_stale``) is cancelled instead."""
    swap = _get_swap(user, swap_id)
    if user.pk != swap.target_user_id:
        raise ApiError(403, "not_target", "Only the asked person decides")
    source, offer = swap.source_assignment, swap.target_assignment
    stale = False
    with transaction.atomic():
        locked = Swap.objects.select_for_update().get(pk=swap.pk)
        if locked.status != Swap.Status.PENDING:
            raise ApiError(409, "swap_closed", "The swap has already been decided")
        stale = accept and not (
            _swappable(source, swap.requester, swap.target_user)
            and (offer is None or _swappable(offer, swap.target_user, swap.requester))
        )
        if accept and not stale:
            source.assigned_users.remove(swap.requester)
            source.assigned_users.add(swap.target_user)
            if offer is not None:
                offer.assigned_users.remove(swap.target_user)
                offer.assigned_users.add(swap.requester)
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
        "duty": source.duty_type.name,
        "when": when(source),
    }
    url = f"/apartments/{swap.apartment_id}/cleaning"
    notify(
        swap.requester,
        Event.SWAP_DECIDED,
        context,
        apartment=swap.apartment,
        related=swap,
        action_url=url,
        email=True,
    )
    owner = swap.apartment.owner
    if owner.pk not in (swap.requester_id, swap.target_user_id):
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
    """Sunday from 18:00: the plan of the coming week; from 08:00: the duties of the day.
    Each (person, week or duty) once; one failing week or duty does not stop the others."""
    local = timezone.localtime(now)
    today = local.date()
    if local.weekday() == 6 and local.hour >= 18:
        monday = today + timedelta(days=1)
        for slot in CleaningScheduleSlot.objects.filter(week_start=monday, is_skipped=False):
            run.attempt(f"cleaning week {slot.pk}", partial(_week_plan, slot, now))
    if local.hour >= REMINDER_HOUR:
        day_duties = (
            Assignment.objects.filter(
                assigned_date=today,
                status=Assignment.Status.PENDING,
                schedule_slot__is_skipped=False,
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
    for person, labels in duties.values():
        if last_notified(person, Event.CLEANING_WEEK, slot) is None:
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
    sent = 0
    for person in assignment.assigned_users.all():
        if last_notified(person, Event.CLEANING_DAY, assignment) is None:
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
