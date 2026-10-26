import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from spacemind_domain.errors import (
    CatalogError,
    ConflictError,
    DomainError,
    NotFoundError,
    ScopeExceededError,
    ValidationIssue,
)
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger("spacemind.api")

PROBLEM_MEDIA_TYPE = "application/problem+json"


def _problem(
    status_code: int,
    code: str,
    title: str,
    detail: str,
    issues: list[ValidationIssue] | None = None,
) -> JSONResponse:
    content: dict[str, Any] = {
        "type": "about:blank",
        "title": title,
        "status": status_code,
        "code": code,
        "detail": detail,
    }
    if issues:
        content["issues"] = [issue.model_dump(by_alias=True, exclude_none=True) for issue in issues]
    return JSONResponse(
        status_code=status_code,
        content=content,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
        if isinstance(exc, NotFoundError):
            status_code = 404
        elif isinstance(exc, ConflictError):
            status_code = 409
        elif isinstance(exc, (CatalogError, ScopeExceededError)):
            status_code = 422
        else:
            status_code = 422
        return _problem(
            status_code=status_code,
            code=exc.code,
            title=exc.title,
            detail=exc.detail,
            issues=exc.issues,
        )

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        issues = []
        for error in exc.errors():
            path = ".".join(str(part) for part in error["loc"])
            issues.append(
                ValidationIssue(
                    code=error["type"].upper(),
                    path=path or "$",
                    message=error["msg"],
                )
            )
        return _problem(
            status_code=422,
            code="VALIDATION_ERROR",
            title="La petición no es válida",
            detail="el cuerpo o los parámetros no cumplen el contrato",
            issues=issues,
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(_: Request, exc: IntegrityError) -> JSONResponse:
        logger.warning("Database integrity error: %s", type(exc).__name__)
        return _problem(
            status_code=409,
            code="CONFLICT",
            title="Conflicto de integridad",
            detail="la operación entra en conflicto con datos existentes",
        )
