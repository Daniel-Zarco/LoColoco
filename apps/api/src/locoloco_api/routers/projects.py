from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from locoloco_domain.entities import ProjectEntity
from locoloco_domain.errors import NotFoundError
from locoloco_persistence.repositories import PlanRepository, ProjectRepository

from locoloco_api.demo import (
    DemoAccessDep,
    assert_project_access,
    ensure_demo_project,
)
from locoloco_api.deps import CatalogDep, SessionDep, SettingsDep
from locoloco_api.schemas import ProjectCreate, ProjectDetail

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectEntity, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    session: SessionDep,
    settings: SettingsDep,
    demo: DemoAccessDep,
) -> ProjectEntity:
    if settings.demo_mode and not demo.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La creación de proyectos está deshabilitada en la demo.",
        )
    project = ProjectRepository(session).create(payload.name, payload.description)
    session.commit()
    return project


@router.get("", response_model=list[ProjectEntity])
def list_projects(
    session: SessionDep,
    catalog: CatalogDep,
    settings: SettingsDep,
    demo: DemoAccessDep,
) -> list[ProjectEntity]:
    repository = ProjectRepository(session)
    if demo.is_admin:
        return repository.list_all()
    assert demo.owner_id is not None
    ensure_demo_project(session, demo, catalog, settings.demo_max_sessions)
    return repository.list_for_owner(demo.owner_id)


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project(
    project_id: UUID,
    session: SessionDep,
    catalog: CatalogDep,
    settings: SettingsDep,
    demo: DemoAccessDep,
) -> ProjectDetail:
    if not demo.is_admin:
        ensure_demo_project(session, demo, catalog, settings.demo_max_sessions)
    assert_project_access(session, demo, project_id)
    project = ProjectRepository(session).get(project_id)
    if project is None:
        raise NotFoundError(f"no existe el proyecto {project_id}")
    plans = PlanRepository(session).list_for_project(project_id)
    return ProjectDetail(project=project, plans=plans)
