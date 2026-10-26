from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from spacemind_domain.common import to_camel
from spacemind_domain.entities import PlanEntity, PlanVersionEntity, ProjectEntity
from spacemind_domain.plan import PlanDocument
from spacemind_domain.validation import PlanLimits, PlanValidationReport


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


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
