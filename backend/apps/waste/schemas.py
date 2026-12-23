from datetime import date
from typing import Annotated, Self

from ninja import Schema
from pydantic import Field, StringConstraints, model_validator

from apps.waste.models import WasteFraction

Label = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]


class PickupIn(Schema):
    """``label``: the name of the waste, only (and always) for ``OTHER``."""

    fraction: WasteFraction
    label: Label = ""
    date: date

    @model_validator(mode="after")
    def _label_of_other(self) -> Self:
        if (self.fraction == WasteFraction.OTHER) != bool(self.label):
            raise ValueError("label: required for OTHER, not used for the rest")
        return self


class PickupsIn(Schema):
    pickups: Annotated[list[PickupIn], Field(min_length=1, max_length=200)]


class PickupPatch(Schema):
    date: date


class PickupOut(Schema):
    id: int
    fraction: WasteFraction
    label: str
    date: date


class PickupsAddedOut(Schema):
    """``skipped``: the ones already in the calendar."""

    added: int
    skipped: int


class PickupsRemovedOut(Schema):
    removed: int
