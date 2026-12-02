from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from shapely.geometry import Polygon


class GeometryConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    wall_tolerance_mm: int = Field(default=10, ge=0)
    overlap_tolerance_mm2: float = Field(default=1.0, ge=0)
    door_clearance_mm: int = Field(default=800, gt=0)
    passage_clearance_mm: int = Field(default=600, gt=0)
    min_aisle_mm: int = Field(default=600, gt=0)
    window_access_mm: int = Field(default=300, ge=0)
    grid_resolution_mm: int = Field(default=50, gt=0)


Severity = Literal["hard", "quality"]


class GeometryViolation(BaseModel):
    model_config = ConfigDict(frozen=True)

    rule_id: str
    code: str
    severity: Severity
    message: str
    explanation: str
    entity_ids: list[str] = Field(default_factory=list)
    room_id: str | None = None
    measured: float | None = None
    limit: float | None = None
    unit: str | None = None


class RoomMetrics(BaseModel):
    model_config = ConfigDict(frozen=True)

    room_id: str
    area_mm2: int
    occupied_area_mm2: int
    free_area_mm2: int
    free_ratio: float
    passable_area_mm2: int
    passable_ratio: float
    door_count: int
    free_connected: bool
    connected: bool
    min_aisle_ok: bool
    grid_resolution_mm: int


class GeometryReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    valid: bool
    hard_violations: list[GeometryViolation]
    quality_violations: list[GeometryViolation]
    rooms: dict[str, RoomMetrics]
    checked_rules: list[str]
    config: GeometryConfig


@dataclass(frozen=True)
class FixedObstacle:
    id: str
    polygon: Polygon
