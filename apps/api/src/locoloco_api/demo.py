"""Anonymous demo sessions, ownership checks and lightweight abuse controls.

The production demo does not have accounts. The browser sends an opaque,
random ``X-Demo-Session`` header. Its UUIDv5 owner id scopes projects, plans and
jobs; the canonical seeded homes have ``owner_id = NULL`` and are never writable
through a demo session.
"""

from __future__ import annotations

import re
import secrets
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import Depends, HTTPException, Request, status
from locoloco_domain.catalog import Catalog
from locoloco_persistence.models import (
    Alternative,
    Job,
    Plan,
    PlanVersion,
    Project,
    Redistribution,
)
from locoloco_persistence.repositories import (
    CatalogRepository,
    PlanRepository,
    ProjectRepository,
)
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

_SESSION_TOKEN = re.compile(r"^[A-Za-z0-9_-]{20,128}$")
_DEMO_OWNER_NAMESPACE = "locoloco-demo-session"


@dataclass(frozen=True)
class DemoAccess:
    owner_id: UUID | None
    token: str | None
    is_admin: bool


def get_demo_access(request: Request) -> DemoAccess:
    settings = request.app.state.settings
    if not settings.demo_mode:
        return DemoAccess(owner_id=None, token=None, is_admin=True)

    admin_token = request.headers.get("X-Admin-Token")
    if (
        settings.demo_admin_token
        and admin_token is not None
        and secrets.compare_digest(admin_token, settings.demo_admin_token)
    ):
        return DemoAccess(owner_id=None, token=None, is_admin=True)

    token = request.headers.get(settings.demo_session_header)
    if token is None or not _SESSION_TOKEN.fullmatch(token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Falta una sesión demo válida.",
        )
    owner_id = uuid5(NAMESPACE_URL, f"{_DEMO_OWNER_NAMESPACE}:{token}")
    return DemoAccess(owner_id=owner_id, token=token, is_admin=False)


DemoAccessDep = Annotated[DemoAccess, Depends(get_demo_access)]


def _owner_project(session: Session, owner_id: UUID) -> Project | None:
    return session.execute(
        select(Project).where(Project.owner_id == owner_id).order_by(Project.created_at).limit(1)
    ).scalar_one_or_none()


def ensure_demo_project(
    session: Session,
    demo: DemoAccess,
    catalog: Catalog,
    max_sessions: int = 200,
) -> None:
    """Clone the canonical example homes once per anonymous browser session."""

    if demo.is_admin or demo.owner_id is None:
        return
    if _owner_project(session, demo.owner_id) is not None:
        return
    active_sessions = int(
        session.execute(
            select(func.count(Project.id)).where(Project.owner_id.is_not(None))
        ).scalar_one()
    )
    if active_sessions >= max_sessions:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El cupo temporal de sesiones demo está completo.",
        )

    # Two simultaneous first requests from the same session must not clone twice.
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"{_DEMO_OWNER_NAMESPACE}:{demo.owner_id}"},
    )
    if _owner_project(session, demo.owner_id) is not None:
        return

    project_repository = ProjectRepository(session)
    template = project_repository.find_template()
    if template is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No hay viviendas de ejemplo sembradas para el modo demo.",
        )
    template_plans = PlanRepository(session).list_for_project(template.id)
    if not template_plans:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El proyecto de ejemplo no tiene planos.",
        )

    project = project_repository.create(
        name=template.name,
        description=template.description,
        owner_id=demo.owner_id,
    )
    catalog_map = CatalogRepository(session).ensure(catalog)
    plan_repository = PlanRepository(session)
    for plan in template_plans:
        head = plan_repository.get_head(plan.id)
        if head is None:
            continue
        document = plan_repository.get_document(head.id)
        plan_repository.create_import(
            project.id,
            document,
            catalog_map,
            note="Copia de sesión demo",
        )
    session.flush()


def assert_project_access(session: Session, demo: DemoAccess, project_id: UUID) -> None:
    if demo.is_admin:
        return
    if (
        demo.owner_id is None
        or ProjectRepository(session).get_for_owner(project_id, demo.owner_id) is None
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proyecto no encontrado.")


def assert_plan_access(session: Session, demo: DemoAccess, plan_id: UUID) -> None:
    if demo.is_admin:
        return
    plan = session.get(Plan, plan_id)
    if plan is None or demo.owner_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plano no encontrado.")
    assert_project_access(session, demo, plan.project_id)


def assert_version_access(session: Session, demo: DemoAccess, version_id: UUID) -> None:
    if demo.is_admin:
        return
    version = session.get(PlanVersion, version_id)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Versión no encontrada.")
    assert_plan_access(session, demo, version.plan_id)


def assert_redistribution_access(
    session: Session,
    demo: DemoAccess,
    redistribution_id: UUID,
) -> None:
    if demo.is_admin:
        return
    redistribution = session.get(Redistribution, redistribution_id)
    if redistribution is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Redistribución no encontrada.",
        )
    assert_version_access(session, demo, redistribution.plan_version_id)


def assert_alternative_access(
    session: Session,
    demo: DemoAccess,
    alternative_id: UUID,
) -> None:
    if demo.is_admin:
        return
    alternative = session.get(Alternative, alternative_id)
    if alternative is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alternativa no encontrada.",
        )
    assert_redistribution_access(session, demo, alternative.redistribution_id)


def active_jobs_for_owner(session: Session, owner_id: UUID) -> int:
    return int(
        session.execute(
            select(func.count(Job.id))
            .join(Redistribution, Job.ref_id == Redistribution.id)
            .join(PlanVersion, Redistribution.plan_version_id == PlanVersion.id)
            .join(Plan, PlanVersion.plan_id == Plan.id)
            .join(Project, Plan.project_id == Project.id)
            .where(
                Project.owner_id == owner_id,
                Job.status.in_(("queued", "running")),
            )
        ).scalar_one()
    )


def active_jobs_total(session: Session) -> int:
    return int(
        session.execute(
            select(func.count(Job.id)).where(Job.status.in_(("queued", "running")))
        ).scalar_one()
    )


class DemoRateLimiter:
    def __init__(self) -> None:
        self._entries: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: int = 3600) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            entries = [value for value in self._entries.get(key, []) if value >= cutoff]
            if len(entries) >= limit:
                self._entries[key] = entries
                return False
            entries.append(now)
            self._entries[key] = entries
            return True


demo_rate_limiter = DemoRateLimiter()


def iter_demo_projects(session: Session, demo: DemoAccess) -> Iterator[Project]:
    if demo.owner_id is None:
        return
    yield from session.execute(select(Project).where(Project.owner_id == demo.owner_id)).scalars()
