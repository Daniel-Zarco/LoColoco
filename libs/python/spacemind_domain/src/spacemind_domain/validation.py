from pydantic import BaseModel, ConfigDict, Field

from spacemind_domain.canonical import content_hash
from spacemind_domain.catalog import Catalog
from spacemind_domain.common import CanonicalModel, to_camel
from spacemind_domain.errors import CatalogError, ScopeExceededError, ValidationIssue
from spacemind_domain.plan import PlanDocument


class PlanLimits(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    max_rooms_per_plan: int = Field(default=10, gt=0)
    max_furniture_per_plan: int = Field(default=50, gt=0)


class PlanValidationReport(CanonicalModel):
    valid: bool
    schema_version: str
    catalog_version: str
    content_hash: str
    rooms: int
    furniture: int
    issues: list[ValidationIssue] = Field(default_factory=list)


def validate_plan(
    plan: PlanDocument,
    catalog: Catalog,
    limits: PlanLimits,
) -> PlanValidationReport:
    issues: list[ValidationIssue] = []

    if len(plan.rooms) > limits.max_rooms_per_plan:
        issues.append(
            ValidationIssue(
                code="SCOPE_EXCEEDED",
                path="rooms",
                message=(
                    f"{len(plan.rooms)} habitaciones superan el máximo "
                    f"configurado de {limits.max_rooms_per_plan}"
                ),
            )
        )

    if len(plan.furniture) > limits.max_furniture_per_plan:
        issues.append(
            ValidationIssue(
                code="SCOPE_EXCEEDED",
                path="furniture",
                message=(
                    f"{len(plan.furniture)} muebles superan el máximo "
                    f"configurado de {limits.max_furniture_per_plan}"
                ),
            )
        )

    if issues:
        raise ScopeExceededError("el plano supera los límites configurados", issues)

    if plan.catalog_version != catalog.catalog_version:
        raise CatalogError(
            "la versión del catálogo del plano no está disponible",
            [
                ValidationIssue(
                    code="CATALOG_VERSION_MISMATCH",
                    path="catalogVersion",
                    message=(
                        f"el plano usa {plan.catalog_version} y el catálogo "
                        f"disponible es {catalog.catalog_version}"
                    ),
                )
            ],
        )

    known_codes = {item.code for item in catalog.items}
    for index, furniture in enumerate(plan.furniture):
        if furniture.catalog_id not in known_codes:
            issues.append(
                ValidationIssue(
                    code="UNKNOWN_CATALOG_ITEM",
                    path=f"furniture.{index}.catalogId",
                    message=f"el catálogo no contiene {furniture.catalog_id}",
                )
            )

    if issues:
        raise CatalogError("el plano referencia muebles desconocidos", issues)

    return PlanValidationReport(
        valid=True,
        schema_version=plan.schema_version,
        catalog_version=plan.catalog_version,
        content_hash=content_hash(plan),
        rooms=len(plan.rooms),
        furniture=len(plan.furniture),
    )
