from typing import Any, Self

from pydantic import Field, model_validator

from spacemind_domain.common import CanonicalId, CanonicalModel, Clearance, PositiveMm
from spacemind_domain.plan import RoomType, WallAffinity


class CatalogItem(CanonicalModel):
    code: CanonicalId
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=80)
    room_types: list[RoomType] = Field(min_length=1)
    default_width_mm: PositiveMm
    default_depth_mm: PositiveMm
    default_height_mm: PositiveMm
    wall_affinity: WallAffinity = "none"
    clearance: Clearance = Field(default_factory=Clearance)
    stackable: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_room_types(self) -> Self:
        if len(self.room_types) != len(set(self.room_types)):
            raise ValueError("los tipos de habitación no pueden repetirse")
        return self


class Catalog(CanonicalModel):
    catalog_version: str = Field(min_length=1, max_length=64)
    items: list[CatalogItem] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_codes(self) -> Self:
        codes = [item.code for item in self.items]
        if len(codes) != len(set(codes)):
            raise ValueError("los códigos de catálogo deben ser únicos")
        return self

    def item_by_code(self, code: str) -> CatalogItem | None:
        return next((item for item in self.items if item.code == code), None)
