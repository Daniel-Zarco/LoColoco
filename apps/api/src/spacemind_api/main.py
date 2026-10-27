import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from spacemind_api.config import Settings, get_settings
from spacemind_api.errors import install_error_handlers
from spacemind_api.routers import (
    alternatives,
    catalog,
    meta,
    plans,
    projects,
    redistributions,
)
from spacemind_persistence import check_database, create_database_engine

logger = logging.getLogger("spacemind.api")

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None, database_engine: Engine | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    engine = database_engine or create_database_engine(resolved_settings.database_url)

    app = FastAPI(title=resolved_settings.app_name, version=resolved_settings.api_version)
    app.state.settings = resolved_settings
    app.state.database_engine = engine
    app.state.session_factory = sessionmaker(
        bind=engine,
        class_=Session,
        expire_on_commit=False,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    app.include_router(meta.router, prefix=API_PREFIX)
    app.include_router(projects.router, prefix=API_PREFIX)
    app.include_router(plans.router, prefix=API_PREFIX)
    app.include_router(redistributions.router, prefix=API_PREFIX)
    app.include_router(alternatives.router, prefix=API_PREFIX)
    app.include_router(catalog.router, prefix=API_PREFIX)
    install_error_handlers(app)

    @app.get("/health", tags=["ops"])
    @app.get("/health/live", tags=["ops"])
    def health() -> JSONResponse:
        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "service": resolved_settings.app_name,
                "environment": resolved_settings.environment,
                "version": resolved_settings.api_version,
            },
        )

    @app.get("/ready", tags=["ops"])
    @app.get("/health/ready", tags=["ops"])
    def ready() -> JSONResponse:
        try:
            check_database(app.state.database_engine)
        except SQLAlchemyError as exc:
            logger.warning("Database readiness check failed: %s", type(exc).__name__)
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "checks": {"database": "error"}},
            )
        return JSONResponse(
            status_code=200,
            content={"status": "ready", "checks": {"database": "ok"}},
        )

    return app


app = create_app()
