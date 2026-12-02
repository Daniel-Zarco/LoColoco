from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from locoloco_domain.canonical import canonical_json
from locoloco_domain.entities import PlanVersionEntity
from locoloco_domain.plan import PlanDocument
from locoloco_domain.validation import PlanValidationReport, validate_plan
from locoloco_persistence.repositories import CatalogRepository, PlanRepository

from locoloco_api.demo import (
    DemoAccessDep,
    assert_plan_access,
    assert_project_access,
    assert_version_access,
)
from locoloco_api.deps import CatalogDep, LimitsDep, SessionDep, SettingsDep
from locoloco_api.schemas import (
    ImportResponse,
    PlanDetail,
    VersionSaveRequest,
    VersionSaveResponse,
)

router = APIRouter(tags=["plans"])


@router.post(
    "/projects/{project_id}/plans/import",
    response_model=ImportResponse,
    status_code=status.HTTP_201_CREATED,
)
def import_plan(
    project_id: UUID,
    plan: PlanDocument,
    session: SessionDep,
    catalog: CatalogDep,
    limits: LimitsDep,
    settings: SettingsDep,
    demo: DemoAccessDep,
) -> ImportResponse:
    if settings.demo_mode and not demo.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La importación de planos está deshabilitada en la demo.",
        )
    assert_project_access(session, demo, project_id)
    report = validate_plan(plan, catalog, limits)
    catalog_map = CatalogRepository(session).ensure(catalog)
    plan_entity, version = PlanRepository(session).create_import(
        project_id=project_id,
        plan=plan,
        catalog_map=catalog_map,
    )
    session.commit()
    return ImportResponse(plan=plan_entity, version=version, validation=report)


@router.get("/plans/{plan_id}", response_model=PlanDetail)
def get_plan(
    plan_id: UUID,
    session: SessionDep,
    demo: DemoAccessDep,
) -> PlanDetail:
    assert_plan_access(session, demo, plan_id)
    repository = PlanRepository(session)
    return PlanDetail(
        plan=repository.get_plan(plan_id),
        head_version=repository.get_head(plan_id),
    )


@router.get(
    "/plans/{plan_id}/versions",
    response_model=list[PlanVersionEntity],
)
def list_plan_versions(
    plan_id: UUID,
    session: SessionDep,
    demo: DemoAccessDep,
) -> list[PlanVersionEntity]:
    assert_plan_access(session, demo, plan_id)
    return PlanRepository(session).list_versions(plan_id)


@router.post(
    "/plans/{plan_id}/versions",
    response_model=VersionSaveResponse,
    status_code=status.HTTP_201_CREATED,
)
def save_plan_version(
    plan_id: UUID,
    payload: VersionSaveRequest,
    response: Response,
    session: SessionDep,
    catalog: CatalogDep,
    limits: LimitsDep,
    demo: DemoAccessDep,
) -> VersionSaveResponse:
    assert_plan_access(session, demo, plan_id)
    report = validate_plan(payload.plan, catalog, limits)
    catalog_map = CatalogRepository(session).ensure(catalog)
    version, created = PlanRepository(session).create_child_version(
        plan_id=plan_id,
        base_version_id=payload.base_version_id,
        plan=payload.plan,
        catalog_map=catalog_map,
        note=payload.note,
    )
    session.commit()
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return VersionSaveResponse(version=version, created=created, validation=report)


@router.get(
    "/plan-versions/{version_id}",
    response_model=PlanDocument,
    response_model_exclude_none=True,
)
def get_plan_version(
    version_id: UUID,
    session: SessionDep,
    demo: DemoAccessDep,
) -> PlanDocument:
    assert_version_access(session, demo, version_id)
    return PlanRepository(session).get_document(version_id)


@router.post(
    "/plan-versions/{version_id}/validate",
    response_model=PlanValidationReport,
)
def validate_plan_version(
    version_id: UUID,
    session: SessionDep,
    catalog: CatalogDep,
    limits: LimitsDep,
    demo: DemoAccessDep,
) -> PlanValidationReport:
    assert_version_access(session, demo, version_id)
    document = PlanRepository(session).get_document(version_id)
    return validate_plan(document, catalog, limits)


@router.get("/plan-versions/{version_id}/export")
def export_plan_version(
    version_id: UUID,
    session: SessionDep,
    demo: DemoAccessDep,
) -> Response:
    assert_version_access(session, demo, version_id)
    repository = PlanRepository(session)
    document = repository.get_document(version_id)
    return Response(
        content=canonical_json(document),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="locoloco-{version_id}.json"'},
    )
