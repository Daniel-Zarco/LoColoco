from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


CanonicalId = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$",
    ),
]

Mm = Annotated[int, Field(strict=True)]
PositiveMm = Annotated[int, Field(strict=True, gt=0)]
NonNegativeMm = Annotated[int, Field(strict=True, ge=0)]
Point = Annotated[list[Mm], Field(min_length=2, max_length=2)]


class CanonicalModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        strict=True,
    )


class EntityModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class Clearance(CanonicalModel):
    front: NonNegativeMm = 0
    back: NonNegativeMm = 0
    left: NonNegativeMm = 0
    right: NonNegativeMm = 0
