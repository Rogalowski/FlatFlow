"""Weekly cleaning calendar: duties, weeks, assignments and swap requests."""

from typing import TYPE_CHECKING

from django.conf import settings
from django.db import models

from apps.apartments.models import Apartment

if TYPE_CHECKING:
    from apps.accounts.models import User


class CleaningDutyType(models.Model):
    """A duty or zone of the apartment (whole apartment, kitchen, bathroom...)."""

    apartment = models.ForeignKey(
        Apartment, on_delete=models.CASCADE, related_name="cleaning_duties"
    )
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True)
    color_hex = models.CharField(max_length=7, default="#2D6A4F")
    icon = models.CharField(max_length=40, blank=True)
    is_default = models.BooleanField(default=False)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return self.name


class CleaningScheduleSlot(models.Model):
    """One week of the calendar, from ``Apartment.week_starts_on`` (Monday by default);
    ``is_skipped`` is the sheet's 'NIKT'."""

    apartment = models.ForeignKey(
        Apartment, on_delete=models.CASCADE, related_name="cleaning_slots"
    )
    week_start = models.DateField()
    week_end = models.DateField()
    iso_year = models.PositiveSmallIntegerField()
    iso_week = models.PositiveSmallIntegerField()
    is_skipped = models.BooleanField(default=False)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["week_start"]
        constraints = [
            models.UniqueConstraint(fields=["apartment", "week_start"], name="one_slot_per_week")
        ]

    def __str__(self) -> str:
        return f"{self.iso_year}-W{self.iso_week:02d}"


class CleaningTaskAssignment(models.Model):
    """A duty in a week for one or more people: the whole week (``assigned_date`` None) or a day."""

    class Status(models.TextChoices):
        PENDING = "PENDING"
        DONE = "DONE"
        SKIPPED = "SKIPPED"

    schedule_slot = models.ForeignKey(
        CleaningScheduleSlot, on_delete=models.CASCADE, related_name="assignments"
    )
    duty_type = models.ForeignKey(CleaningDutyType, on_delete=models.PROTECT, related_name="+")
    assigned_date = models.DateField(null=True, blank=True)
    assigned_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name="cleaning_assignments"
    )
    status = models.CharField(max_length=7, choices=Status.choices, default=Status.PENDING)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True)
    # A resident booked the duty for himself (H6 of stage 10); he may call the booking off
    booked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = [
            "schedule_slot__week_start",
            models.F("assigned_date").asc(nulls_first=True),
            "duty_type__sort_order",
            "id",
        ]

    def __str__(self) -> str:
        return f"{self.duty_type_id} in {self.schedule_slot_id}"


class CleaningSwapRequest(models.Model):
    """A duty handed to someone else (H4, H5 of stage 10): the calendar takes it at once
    (``applied_at``), the target confirms or rejects, and a rejection (or the requester's
    withdrawal) brings the previous people back. ``from_user``: whose duty moves — the
    requester himself, or one of the assigned people when the owner asks (empty in requests
    made before stage 10: the requester). An older request without ``applied_at`` changes the
    calendar only when accepted."""

    class Status(models.TextChoices):
        PENDING = "PENDING"
        ACCEPTED = "ACCEPTED"
        REJECTED = "REJECTED"
        CANCELLED = "CANCELLED"

    apartment = models.ForeignKey(Apartment, on_delete=models.CASCADE, related_name="+")
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    source_assignment = models.ForeignKey(
        CleaningTaskAssignment, on_delete=models.CASCADE, related_name="+"
    )
    target_assignment = models.ForeignKey(
        CleaningTaskAssignment, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.PENDING)
    message = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    applied_at = models.DateTimeField(null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["source_assignment"],
                condition=models.Q(status="PENDING"),
                name="one_pending_swap_per_duty",
            )
        ]

    def __str__(self) -> str:
        return f"{self.requester_id} -> {self.target_user_id} ({self.status})"

    @property
    def giver(self) -> User:
        """Whose duty moves to the target (the requester in requests before stage 10)."""
        return self.from_user or self.requester
