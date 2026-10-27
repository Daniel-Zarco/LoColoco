from pydantic import BaseModel, ConfigDict


class ValidationIssue(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    code: str
    path: str
    message: str


class DomainError(Exception):
    code = "DOMAIN_ERROR"
    title = "Domain error"

    def __init__(
        self,
        detail: str,
        issues: list[ValidationIssue] | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.issues = issues or []


class PlanValidationError(DomainError):
    code = "VALIDATION_ERROR"
    title = "El plano no es válido"


class ScopeExceededError(DomainError):
    code = "SCOPE_EXCEEDED"
    title = "El plano supera los límites del MVP"


class CatalogError(DomainError):
    code = "CATALOG_INVALID"
    title = "El catálogo no es válido"


class NotFoundError(DomainError):
    code = "NOT_FOUND"
    title = "Recurso no encontrado"


class ConflictError(DomainError):
    code = "CONFLICT"
    title = "Conflicto de versión"
