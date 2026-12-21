"""Shared pieces of API schemas: Decimal types with their column precision and the PATCH base."""

from decimal import Decimal
from typing import Annotated, Any, ClassVar, Self

from ninja import Schema
from pydantic import Field, model_validator

Money = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
AreaM2 = Annotated[Decimal, Field(gt=0, max_digits=6, decimal_places=2)]
Weight = Annotated[Decimal, Field(ge=0, le=1, max_digits=6, decimal_places=4)]


class PatchSchema(Schema):
    """PATCH body: omitted fields stay unchanged, ``null`` is accepted only for ``NULLABLE`` ones.

    ``changes()`` returns the fields the client sent.
    """

    NULLABLE: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def _reject_nulls(self) -> Self:
        nulls = sorted(
            name
            for name in self.model_fields_set
            if getattr(self, name) is None and name not in self.NULLABLE
        )
        if nulls:
            raise ValueError(f"null is not allowed for: {', '.join(nulls)}")
        return self

    def changes(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)
