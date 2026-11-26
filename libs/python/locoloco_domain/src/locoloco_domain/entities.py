from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from locoloco_domain.common import CanonicalId, EntityModel

SourceType = Literal["json", "editor", "manual", "dxf", "vision"]
JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
JobType = Literal["redistribution"]
RedistributionResultStatus = Literal["complete", "partial", "infeasible"]
AlternativeStatus = Literal["proposed", "accepted", "rejected"]
MoveType = Literal["stay", "move", "swap"]


class ProjectEntity(EntityModel):
    id: UUID
    name: str
    description: str | None = None
    is_test: bool = False
    created_at: datetime
    updated_at: datetime


class PlanEntity(EntityModel):
    id: UUID
    project_id: UUID
    canonical_id: CanonicalId
    name: str
    source_type: SourceType
    source_ref: str | None = None
    created_at: datetime


class PlanVersionEntity(EntityModel):
    id: UUID
    plan_id: UUID
    version_no: int
    parent_version_id: UUID | None = None
    schema_version: str
    catalog_version: str
    content_hash: str = Field(min_length=64, max_length=64)
    created_at: datetime
    created_by: str
    note: str | None = None


class RedistributionEntity(EntityModel):
    id: UUID
    plan_version_id: UUID
    mode: str
    room_ids: list[UUID]
    options: dict[str, Any]
    result_status: RedistributionResultStatus | None = None
    error_code: str | None = None
    error_detail: dict[str, Any] | None = None
    idempotency_key: str | None = None
    request_hash: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class JobEntity(EntityModel):
    id: UUID
    type: JobType
    ref_id: UUID
    status: JobStatus
    progress: int
    attempts: int
    available_at: datetime
    locked_at: datetime | None = None
    locked_by: str | None = None
    last_error: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class AlternativeEntity(EntityModel):
    id: UUID
    redistribution_id: UUID
    rank: int
    score: float
    score_breakdown: dict[str, Any]
    status: AlternativeStatus
    proposed_snapshot: dict[str, Any]
    validation_report: dict[str, Any]
    solver_stats: dict[str, Any]
    created_at: datetime


class AlternativeMoveEntity(EntityModel):
    id: UUID
    alternative_id: UUID
    furniture_id: CanonicalId
    move_type: MoveType
    from_room_id: CanonicalId
    to_room_id: CanonicalId
    from_pose: dict[str, Any]
    to_pose: dict[str, Any]
    locked: bool
