from datetime import datetime
from typing import Any, Literal, Self
from uuid import UUID

from locoloco_domain.common import to_camel
from locoloco_domain.entities import (
    AlternativeStatus,
    JobStatus,
    MoveType,
    PlanEntity,
    PlanVersionEntity,
    ProjectEntity,
    RedistributionResultStatus,
)
from locoloco_domain.plan import PlanDocument, Pose
from locoloco_domain.validation import PlanLimits, PlanValidationReport
from locoloco_geometry.models import GeometryReport
from pydantic import BaseModel, ConfigDict, Field, model_validator


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


DEFAULT_API_ROTATIONS: tuple[Literal[0, 90, 180, 270], ...] = (0, 90, 180, 270)


class ProjectCreate(ApiModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = None


class ProjectDetail(ApiModel):
    project: ProjectEntity
    plans: list[PlanEntity]


class PlanDetail(ApiModel):
    plan: PlanEntity
    head_version: PlanVersionEntity | None = None


class ImportResponse(ApiModel):
    plan: PlanEntity
    version: PlanVersionEntity
    validation: PlanValidationReport


class VersionSaveRequest(ApiModel):
    base_version_id: UUID
    plan: PlanDocument
    note: str | None = Field(default=None, max_length=500)


class VersionSaveResponse(ApiModel):
    version: PlanVersionEntity
    created: bool
    validation: PlanValidationReport


class MetaResponse(ApiModel):
    schema_version: str
    catalog_version: str
    catalog_items: int
    limits: PlanLimits
    scoring: dict[str, float]
    diversity: dict[str, int]
    environment: str
    api_version: str


class GenerationOptions(ApiModel):
    alternatives: int = Field(default=3, ge=1, le=3)
    profile: Literal["balanced"] = "balanced"
    allow_rotation_deg: list[Literal[0, 90, 180, 270]] = Field(
        default_factory=lambda: list(DEFAULT_API_ROTATIONS),
        min_length=1,
    )
    min_aisle_mm: int = Field(default=600, gt=0)
    door_clearance_mm: int = Field(default=800, gt=0)
    min_diversity_mm: int | None = Field(default=None, gt=0)
    keep_items_in_room: bool = True
    preserve_room_function: bool = True
    max_solve_seconds: int | None = Field(default=None, gt=0, le=120)
    seed: int = Field(default=42, ge=0)

    @model_validator(mode="after")
    def validate_rotations(self) -> Self:
        if len(self.allow_rotation_deg) != len(set(self.allow_rotation_deg)):
            raise ValueError("las rotaciones permitidas no pueden repetirse")
        return self


class EffectiveGenerationOptions(GenerationOptions):
    min_diversity_mm: int = Field(gt=0)
    max_solve_seconds: int = Field(gt=0, le=120)


class RedistributionCreateRequest(ApiModel):
    plan_version_id: UUID
    mode: Literal["redistribute", "swap"]
    room_ids: list[str] = Field(min_length=1, max_length=2)
    locked_furniture_ids: list[str] = Field(default_factory=list, max_length=50)
    options: GenerationOptions = Field(default_factory=GenerationOptions)

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if len(self.room_ids) != len(set(self.room_ids)):
            raise ValueError("las habitaciones no pueden repetirse")
        if self.mode == "swap" and len(self.room_ids) != 2:
            raise ValueError("el modo swap requiere exactamente dos habitaciones")
        if len(self.locked_furniture_ids) != len(set(self.locked_furniture_ids)):
            raise ValueError("los muebles bloqueados no pueden repetirse")
        return self


class RedistributionCreateResponse(ApiModel):
    job_id: UUID
    redistribution_id: UUID
    status: JobStatus
    poll_after_ms: int


class RedistributionState(ApiModel):
    id: UUID
    job_id: UUID
    plan_version_id: UUID
    mode: str
    room_ids: list[str]
    locked_furniture_ids: list[str]
    options: EffectiveGenerationOptions
    status: JobStatus
    progress: int
    attempts: int
    result_status: RedistributionResultStatus | None = None
    error_code: str | None = None
    error_detail: dict[str, Any] | None = None
    last_error: dict[str, Any] | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    updated_at: datetime


class ScoreComponent(ApiModel):
    raw: float
    weight: float
    weighted: float


class ScoreBreakdown(ApiModel):
    circulation: ScoreComponent
    free_space: ScoreComponent
    functionality: ScoreComponent
    visual_balance: ScoreComponent


class MoveResponse(ApiModel):
    furniture_id: str
    move_type: MoveType
    from_room_id: str
    to_room_id: str
    from_pose: Pose
    to_pose: Pose
    locked: bool


class AlternativeResponse(ApiModel):
    id: UUID
    redistribution_id: UUID
    rank: int
    score: float
    score_breakdown: ScoreBreakdown
    status: AlternativeStatus
    moves: list[MoveResponse]
    validation: GeometryReport
    proposed_snapshot: PlanDocument
    solver_stats: dict[str, Any]
    created_at: datetime


class AlternativeAcceptResponse(ApiModel):
    alternative_id: UUID
    version: PlanVersionEntity
    created: bool
