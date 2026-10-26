import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from spacemind_domain.catalog import Catalog
from spacemind_domain.errors import (
    CatalogError,
    PlanValidationError,
    ValidationIssue,
)
from spacemind_domain.plan import PlanDocument


def issues_from_pydantic(error: ValidationError) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for item in error.errors():
        path = ".".join(str(part) for part in item["loc"])
        issues.append(
            ValidationIssue(
                code=item["type"].upper(),
                path=path or "$",
                message=item["msg"],
            )
        )
    return issues


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise CatalogError(f"no se pudo leer {path.name}: {exc.strerror}") from exc
    except json.JSONDecodeError as exc:
        raise CatalogError(
            f"{path.name} no contiene JSON válido",
            [
                ValidationIssue(
                    code="INVALID_JSON",
                    path="$",
                    message=f"línea {exc.lineno}, columna {exc.colno}",
                )
            ],
        ) from exc


def load_catalog(path: Path) -> Catalog:
    raw = _read_json(path)
    try:
        return Catalog.model_validate(raw)
    except ValidationError as exc:
        raise CatalogError("el catálogo no cumple el esquema", issues_from_pydantic(exc)) from exc


def load_plan_file(path: Path) -> PlanDocument:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PlanValidationError(f"no se pudo leer {path.name}: {exc.strerror}") from exc
    except json.JSONDecodeError as exc:
        raise PlanValidationError(
            f"{path.name} no contiene JSON válido",
            [
                ValidationIssue(
                    code="INVALID_JSON",
                    path="$",
                    message=f"línea {exc.lineno}, columna {exc.colno}",
                )
            ],
        ) from exc

    try:
        return PlanDocument.model_validate(raw)
    except ValidationError as exc:
        raise PlanValidationError(
            "el plano no cumple el esquema canónico",
            issues_from_pydantic(exc),
        ) from exc
