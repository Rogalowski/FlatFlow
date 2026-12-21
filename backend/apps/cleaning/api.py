"""Cleaning calendar: duties, weeks, assignments, status and swaps (full paths, root router)."""

from datetime import date

from django.db.models import QuerySet
from django.http import HttpRequest
from ninja import Router, Status

from apps.accounts.services import current_user
from apps.apartments.access import get_membership, require_owner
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
)

router = Router(tags=["cleaning"])
APARTMENT = "/apartments/{apartment_id}"


# --- Duties ------------------------------------------------------------------------------------


@router.get(APARTMENT + "/cleaning-duties/", response=list[DutyOut])
def list_duties(request: HttpRequest, apartment_id: int) -> QuerySet[CleaningDutyType]:
    return get_membership(current_user(request), apartment_id).apartment.cleaning_duties.all()


@router.post(APARTMENT + "/cleaning-duties/", response={201: DutyOut})
def create_duty(
    request: HttpRequest, apartment_id: int, payload: DutyIn
) -> Status[CleaningDutyType]:
    apartment = require_owner(current_user(request), apartment_id)
    return Status(201, CleaningDutyType.objects.create(apartment=apartment, **payload.model_dump()))


@router.patch(APARTMENT + "/cleaning-duties/{duty_id}/", response=DutyOut)
def update_duty(
    request: HttpRequest, apartment_id: int, duty_id: int, payload: DutyPatch
) -> CleaningDutyType:
    duty = services.get_duty(require_owner(current_user(request), apartment_id), duty_id)
    changes = payload.changes()
    for field, value in changes.items():
        setattr(duty, field, value)
    duty.save(update_fields=list(changes))
    return duty


@router.delete(APARTMENT + "/cleaning-duties/{duty_id}/", response={204: None})
def delete_duty(request: HttpRequest, apartment_id: int, duty_id: int) -> Status[None]:
    apartment = require_owner(current_user(request), apartment_id)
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


@router.post(APARTMENT + "/cleaning-slots/", response={201: SlotOut})
def create_slot(
    request: HttpRequest, apartment_id: int, payload: SlotIn
) -> Status[CleaningScheduleSlot]:
    apartment = require_owner(current_user(request), apartment_id)
    return Status(201, services.add_slot(apartment, payload))


@router.post(APARTMENT + "/cleaning-slots/generate-rotation/", response={201: list[SlotOut]})
def generate_rotation(
    request: HttpRequest, apartment_id: int, payload: RotationIn
) -> Status[list[CleaningScheduleSlot]]:
    apartment = require_owner(current_user(request), apartment_id)
    slots = services.generate_rotation(apartment, payload)
    return Status(
        201, list(services.weeks(apartment, None, None).filter(pk__in=[s.pk for s in slots]))
    )


@router.patch(APARTMENT + "/cleaning-slots/{slot_id}/", response=SlotOut)
def update_slot(
    request: HttpRequest, apartment_id: int, slot_id: int, payload: SlotPatch
) -> CleaningScheduleSlot:
    slot = services.get_slot(require_owner(current_user(request), apartment_id), slot_id)
    return services.update_slot(slot, payload.changes())


@router.delete(APARTMENT + "/cleaning-slots/{slot_id}/", response={204: None})
def delete_slot(request: HttpRequest, apartment_id: int, slot_id: int) -> Status[None]:
    apartment = require_owner(current_user(request), apartment_id)
    services.get_slot(apartment, slot_id).delete()
    return Status(204, None)


@router.post(APARTMENT + "/cleaning-slots/{slot_id}/assignments/", response={201: AssignmentOut})
def create_assignment(
    request: HttpRequest, apartment_id: int, slot_id: int, payload: AssignmentIn
) -> Status[CleaningTaskAssignment]:
    """A duty for the whole week (``assigned_date`` omitted) or one day, for 1 or more people."""
    slot = services.get_slot(require_owner(current_user(request), apartment_id), slot_id)
    return Status(201, services.add_assignment(slot, payload))


@router.patch(APARTMENT + "/cleaning-assignments/{assignment_id}/", response=AssignmentOut)
def update_assignment(
    request: HttpRequest, apartment_id: int, assignment_id: int, payload: AssignmentPatch
) -> CleaningTaskAssignment:
    apartment = require_owner(current_user(request), apartment_id)
    return services.update_assignment(
        services.get_assignment(apartment, assignment_id), payload.changes()
    )


@router.delete(APARTMENT + "/cleaning-assignments/{assignment_id}/", response={204: None})
def delete_assignment(request: HttpRequest, apartment_id: int, assignment_id: int) -> Status[None]:
    apartment = require_owner(current_user(request), apartment_id)
    services.get_assignment(apartment, assignment_id).delete()
    return Status(204, None)


@router.patch("/cleaning-assignments/{assignment_id}/status/", response=AssignmentOut)
def set_status(
    request: HttpRequest, assignment_id: int, payload: StatusIn
) -> CleaningTaskAssignment:
    """Tick a duty off (DONE) - the assigned people or the owner."""
    return services.set_status(current_user(request), assignment_id, payload.status)


# --- Swaps -------------------------------------------------------------------------------------


@router.get("/cleaning-swaps/", response=list[SwapOut])
def list_swaps(request: HttpRequest) -> QuerySet[CleaningSwapRequest]:
    """Swaps the user asked for or was asked about."""
    return services.swaps_of(current_user(request))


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
