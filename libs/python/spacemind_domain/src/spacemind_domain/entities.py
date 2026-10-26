from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from spacemind_domain.common import CanonicalId, EntityModel

SourceType = Literal["json", "editor", "manual", "dxf", "vision"]


class ProjectEntity(EntityModel):
    id: UUID
    name: str
    description: str | None = None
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
