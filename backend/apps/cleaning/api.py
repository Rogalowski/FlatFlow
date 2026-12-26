"""Cleaning calendar: duties, weeks, assignments, status and swaps (full paths, root router)."""

from datetime import date
from typing import Literal

from django.db.models import QuerySet
from django.http import HttpRequest
from ninja import Router, Status

from apps.accounts.services import current_user
from apps.apartments.access import get_membership, require_manager
from apps.apartments.models import ApartmentModule
from apps.cleaning import services
from apps.cleaning.models import (
    CleaningDutyType,
    CleaningScheduleSlot,
    CleaningSwapRequest,
    CleaningTaskAssignment,
)
from apps.cleaning.schemas import (
    AssignmentIn,
    AssignmentOut,
    AssignmentPatch,
    BookingIn,
    CopyWeekIn,
    DutyIn,
    DutyOut,
    DutyPatch,
    RespondIn,
    RotationIn,
    SlotIn,
    SlotOut,
    SlotPatch,
    StatusIn,
    SwapIn,
    SwapOut,
    WeekIn,
)

router = Router(tags=["cleaning"])
PART = ApartmentModule.CLEANING  # what a manager needs to change anything here
APARTMENT = "/apartments/{apartment_id}"


# --- Duties ------------------------------------------------------------------------------------


@router.get(APARTMENT + "/cleaning-duties/", response=list[DutyOut])
def list_duties(request: HttpRequest, apartment_id: int) -> QuerySet[CleaningDutyType]:
    return get_membership(current_user(request), apartment_id).apartment.cleaning_duties.all()


@router.post(APARTMENT + "/cleaning-duties/", response={201: DutyOut})
def create_duty(
    request: HttpRequest, apartment_id: int, payload: DutyIn
) -> Status[CleaningDutyType]:
    apartment = require_manager(current_user(request), apartment_id, PART)
    return Status(201, CleaningDutyType.objects.create(apartment=apartment, **payload.model_dump()))


@router.patch(APARTMENT + "/cleaning-duties/{duty_id}/", response=DutyOut)
def update_duty(
    request: HttpRequest, apartment_id: int, duty_id: int, payload: DutyPatch
) -> CleaningDutyType:
    duty = services.get_duty(require_manager(current_user(request), apartment_id, PART), duty_id)
    changes = payload.changes()
    for field, value in changes.items():
        setattr(duty, field, value)
    duty.save(update_fields=list(changes))
    return duty


@router.delete(APARTMENT + "/cleaning-duties/{duty_id}/", response={204: None})
def delete_duty(request: HttpRequest, apartment_id: int, duty_id: int) -> Status[None]:
    apartment = require_manager(current_user(request), apartment_id, PART)
    services.delete_duty(services.get_duty(apartment, duty_id))
    return Status(204, None)


# --- Weeks and assignments ---------------------------------------------------------------------


@router.get(APARTMENT + "/cleaning-slots/", response=list[SlotOut])
def list_slots(
    request: HttpRequest,
    apartment_id: int,
    date_from: date | None = None,
    date_to: date | None = None,
) -> QuerySet[CleaningScheduleSlot]:
    """Weeks overlapping [date_from, date_to] (both optional) with their assignments."""
    apartment = get_membership(current_user(request), apartment_id).apartment
    return services.weeks(apartment, date_from, date_to)


@router.put(APARTMENT + "/cleaning-week/", response={204: None})
def set_week_start(request: HttpRequest, apartment_id: int, payload: WeekIn) -> Status[None]:
    """Another first day of the week; every week of the calendar moves to it."""
    user = current_user(request)
    apartment = require_manager(user, apartment_id, PART)
    services.set_week_start(apartment, payload.week_starts_on, user)
    return Status(204, None)


@router.post(APARTMENT + "/cleaning-slots/", response={201: SlotOut})
def create_slot(
    request: HttpRequest, apartment_id: int, payload: SlotIn
) -> Status[CleaningScheduleSlot]:
    apartment = require_manager(current_user(request), apartment_id, PART)
    return Status(201, services.add_slot(apartment, payload))


@router.post(APARTMENT + "/cleaning-slots/generate-rotation/", response={201: list[SlotOut]})
def generate_rotation(
    request: HttpRequest, apartment_id: int, payload: RotationIn
) -> Status[list[CleaningScheduleSlot]]:
    user = current_user(request)
    apartment = require_manager(user, apartment_id, PART)
    slots = services.generate_rotation(apartment, payload, user)
    return Status(
        201, list(services.weeks(apartment, None, None).filter(pk__in=[s.pk for s in slots]))
    )


@router.post(APARTMENT + "/cleaning-slots/copy-week/", response={201: SlotOut})
def copy_week(
    request: HttpRequest, apartment_id: int, payload: CopyWeekIn
) -> Status[CleaningScheduleSlot]:
    """The duties of the week before, once more in this week."""
    user = current_user(request)
    apartment = require_manager(user, apartment_id, PART)
    slot = services.copy_week(apartment, payload.week_start, user)
    return Status(201, services.weeks(apartment, None, None).get(pk=slot.pk))


@router.patch(APARTMENT + "/cleaning-slots/{slot_id}/", response=SlotOut)
def update_slot(
    request: HttpRequest, apartment_id: int, slot_id: int, payload: SlotPatch
) -> CleaningScheduleSlot:
    slot = services.get_slot(require_manager(current_user(request), apartment_id, PART), slot_id)
    return services.update_slot(slot, payload.changes())


@router.delete(APARTMENT + "/cleaning-slots/{slot_id}/", response={204: None})
def delete_slot(request: HttpRequest, apartment_id: int, slot_id: int) -> Status[None]:
    apartment = require_manager(current_user(request), apartment_id, PART)
    services.delete_slot(services.get_slot(apartment, slot_id))
    return Status(204, None)


@router.post(APARTMENT + "/cleaning-slots/{slot_id}/assignments/", response={201: AssignmentOut})
def create_assignment(
    request: HttpRequest, apartment_id: int, slot_id: int, payload: AssignmentIn
) -> Status[CleaningTaskAssignment]:
    """A duty for the whole week (``assigned_date`` omitted) or one day, for 1 or more people."""
    user = current_user(request)
    slot = services.get_slot(require_manager(user, apartment_id, PART), slot_id)
    return Status(201, services.add_assignment(slot, payload, user))


@router.patch(APARTMENT + "/cleaning-assignments/{assignment_id}/", response=AssignmentOut)
def update_assignment(
    request: HttpRequest, apartment_id: int, assignment_id: int, payload: AssignmentPatch
) -> CleaningTaskAssignment:
    user = current_user(request)
    apartment = require_manager(user, apartment_id, PART)
    return services.update_assignment(
        services.get_assignment(apartment, assignment_id), payload.changes(), user
    )


@router.delete(APARTMENT + "/cleaning-assignments/{assignment_id}/", response={204: None})
def delete_assignment(request: HttpRequest, apartment_id: int, assignment_id: int) -> Status[None]:
    apartment = require_manager(current_user(request), apartment_id, PART)
    services.delete_assignment(services.get_assignment(apartment, assignment_id))
    return Status(204, None)


@router.patch("/cleaning-assignments/{assignment_id}/status/", response=AssignmentOut)
def set_status(
    request: HttpRequest, assignment_id: int, payload: StatusIn
) -> CleaningTaskAssignment:
    """Tick a duty off (DONE) - the assigned people or a manager."""
    return services.set_status(current_user(request), assignment_id, payload.status)


# --- Bookings (H6 of stage 10) -----------------------------------------------------------------


@router.post(APARTMENT + "/cleaning-bookings/", response={201: AssignmentOut})
def book(
    request: HttpRequest, apartment_id: int, payload: BookingIn
) -> Status[CleaningTaskAssignment]:
    """A resident takes a duty for himself (a day or the whole week)."""
    return Status(201, services.book(current_user(request), apartment_id, payload))


@router.delete("/cleaning-bookings/{assignment_id}/", response={204: None})
def unbook(request: HttpRequest, assignment_id: int) -> Status[None]:
    """The author calls his booking off."""
    services.unbook(current_user(request), assignment_id)
    return Status(204, None)


# --- Swaps -------------------------------------------------------------------------------------


@router.get("/cleaning-swaps/", response=list[SwapOut])
def list_swaps(
    request: HttpRequest,
    apartment_id: int | None = None,
    status: Literal["PENDING", "ACCEPTED", "REJECTED", "CANCELLED"] | None = None,
) -> QuerySet[CleaningSwapRequest]:
    """Swaps the user asked for, was asked about or manages the apartment of; optionally of one
    apartment and in one status (the calendar asks for its own)."""
    swaps = services.swaps_of(current_user(request))
    if apartment_id is not None:
        swaps = swaps.filter(apartment_id=apartment_id)
    if status is not None:
        swaps = swaps.filter(status=status)
    return swaps


@router.post("/cleaning-swaps/", response={201: SwapOut})
def request_swap(request: HttpRequest, payload: SwapIn) -> Status[CleaningSwapRequest]:
    return Status(201, services.request_swap(current_user(request), payload))


@router.post("/cleaning-swaps/{swap_id}/respond/", response=SwapOut)
def respond(request: HttpRequest, swap_id: int, payload: RespondIn) -> CleaningSwapRequest:
    return services.respond(current_user(request), swap_id, payload.accept)


@router.post("/cleaning-swaps/{swap_id}/cancel/", response=SwapOut)
def cancel(request: HttpRequest, swap_id: int) -> CleaningSwapRequest:
    """The asking person withdraws a waiting swap."""
    return services.cancel(current_user(request), swap_id)
