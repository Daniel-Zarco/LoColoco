from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request
from spacemind_domain.catalog import Catalog
from spacemind_domain.validation import PlanLimits
from sqlalchemy.orm import Session

from spacemind_api.config import Settings
from spacemind_importers import load_catalog


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_session(request: Request) -> Iterator[Session]:
    session_factory = request.app.state.session_factory
    session: Session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_catalog(settings: Annotated[Settings, Depends(get_settings)]) -> Catalog:
    return load_catalog(Path(settings.catalog_path))


def get_limits(settings: Annotated[Settings, Depends(get_settings)]) -> PlanLimits:
    return PlanLimits(
        max_rooms_per_plan=settings.max_rooms_per_plan,
        max_furniture_per_plan=settings.max_furniture_per_plan,
    )


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[Session, Depends(get_session)]
CatalogDep = Annotated[Catalog, Depends(get_catalog)]
LimitsDep = Annotated[PlanLimits, Depends(get_limits)]
