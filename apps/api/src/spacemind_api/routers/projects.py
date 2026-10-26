from uuid import UUID

from fastapi import APIRouter, status
from spacemind_domain.entities import ProjectEntity
from spacemind_domain.errors import NotFoundError
from spacemind_persistence.repositories import PlanRepository, ProjectRepository

from spacemind_api.deps import SessionDep
from spacemind_api.schemas import ProjectCreate, ProjectDetail

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectEntity, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, session: SessionDep) -> ProjectEntity:
    return ProjectRepository(session).create(payload.name, payload.description)


@router.get("", response_model=list[ProjectEntity])
def list_projects(session: SessionDep) -> list[ProjectEntity]:
    return ProjectRepository(session).list()


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project(project_id: UUID, session: SessionDep) -> ProjectDetail:
    project = ProjectRepository(session).get(project_id)
    if project is None:
        raise NotFoundError(f"no existe el proyecto {project_id}")
    plans = PlanRepository(session).list_for_project(project_id)
    return ProjectDetail(project=project, plans=plans)
