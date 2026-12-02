from uuid import UUID

from fastapi import APIRouter, status
from locoloco_domain.canonical import structure_hash
from locoloco_domain.entities import AlternativeEntity, AlternativeMoveEntity
from locoloco_domain.errors import (
    ConflictError,
    NotFoundError,
    PlanValidationError,
    ValidationIssue,
)
from locoloco_domain.plan import PlanDocument, Pose
from locoloco_domain.validation import validate_plan
from locoloco_geometry.models import GeometryConfig, GeometryReport
from locoloco_geometry.validator import validate_plan_geometry
from locoloco_persistence.jobs import AlternativeRepository, RedistributionRepository
from locoloco_persistence.repositories import CatalogRepository, PlanRepository

from locoloco_api.demo import (
    DemoAccessDep,
    assert_alternative_access,
    assert_redistribution_access,
)
from locoloco_api.deps import CatalogDep, LimitsDep, SessionDep
from locoloco_api.schemas import (
    AlternativeAcceptResponse,
    AlternativeResponse,
    EffectiveGenerationOptions,
    MoveResponse,
    ScoreBreakdown,
)

router = APIRouter(tags=["alternatives"])


def _response(
    alternative: AlternativeEntity,
    moves: list[AlternativeMoveEntity],
) -> AlternativeResponse:
    return AlternativeResponse(
        id=alternative.id,
        redistribution_id=alternative.redistribution_id,
        rank=alternative.rank,
        score=alternative.score,
        score_breakdown=ScoreBreakdown.model_validate(alternative.score_breakdown),
        status=alternative.status,
        moves=[
            MoveResponse(
                furniture_id=move.furniture_id,
                move_type=move.move_type,
                from_room_id=move.from_room_id,
                to_room_id=move.to_room_id,
                from_pose=Pose.model_validate(move.from_pose),
                to_pose=Pose.model_validate(move.to_pose),
                locked=move.locked,
            )
            for move in moves
        ],
        validation=GeometryReport.model_validate(alternative.validation_report),
        proposed_snapshot=PlanDocument.model_validate(alternative.proposed_snapshot),
        solver_stats=alternative.solver_stats,
        created_at=alternative.created_at,
    )


@router.get(
    "/redistributions/{redistribution_id}/alternatives",
    response_model=list[AlternativeResponse],
)
def list_alternatives(
    redistribution_id: UUID,
    session: SessionDep,
    demo: DemoAccessDep,
) -> list[AlternativeResponse]:
    assert_redistribution_access(session, demo, redistribution_id)
    pair = RedistributionRepository(session).get_with_job(redistribution_id)
    if pair is None:
        raise NotFoundError(f"no existe la redistribución {redistribution_id}")
    _, job = pair
    if job.status != "succeeded":
        raise ConflictError("las alternativas solo están disponibles cuando el job terminó")
    repository = AlternativeRepository(session)
    return [
        _response(alternative, repository.get_moves(alternative.id))
        for alternative in repository.list_for_redistribution(redistribution_id)
    ]


@router.get("/alternatives/{alternative_id}", response_model=AlternativeResponse)
def get_alternative(
    alternative_id: UUID,
    session: SessionDep,
    demo: DemoAccessDep,
) -> AlternativeResponse:
    assert_alternative_access(session, demo, alternative_id)
    repository = AlternativeRepository(session)
    alternative = repository.get(alternative_id)
    if alternative is None:
        raise NotFoundError(f"no existe la alternativa {alternative_id}")
    return _response(alternative, repository.get_moves(alternative_id))


@router.post(
    "/alternatives/{alternative_id}/accept",
    response_model=AlternativeAcceptResponse,
    status_code=status.HTTP_201_CREATED,
)
def accept_alternative(
    alternative_id: UUID,
    session: SessionDep,
    catalog: CatalogDep,
    limits: LimitsDep,
    demo: DemoAccessDep,
) -> AlternativeAcceptResponse:
    assert_alternative_access(session, demo, alternative_id)
    repository = AlternativeRepository(session)
    context = repository.get_for_accept(alternative_id)
    if context is None:
        raise NotFoundError(f"no existe la alternativa {alternative_id}")
    alternative = context.alternative
    redistribution = context.redistribution
    if alternative.status != "proposed":
        raise ConflictError("la alternativa ya fue aceptada o rechazada")
    job = RedistributionRepository(session).get_job_for_redistribution(redistribution.id)
    if job is None or job.status != "succeeded":
        raise ConflictError("la redistribución no terminó correctamente")
    if redistribution.result_status not in {"complete", "partial"}:
        raise ConflictError("la redistribución no produjo alternativas aceptables")

    plan_repository = PlanRepository(session)
    plan_repository.lock_plan(context.plan_id)
    head = plan_repository.get_head(context.plan_id)
    if head is None or head.id != redistribution.plan_version_id:
        raise ConflictError("la versión base de la alternativa ya no es la cabeza del plano")

    base = plan_repository.get_document(redistribution.plan_version_id)
    proposed = PlanDocument.model_validate(alternative.proposed_snapshot)
    if structure_hash(proposed) != structure_hash(base):
        raise PlanValidationError(
            "la alternativa modifica la estructura del plano",
            [
                ValidationIssue(
                    code="STRUCTURE_CHANGED",
                    path="alternative.proposedSnapshot",
                    message="muros, habitaciones y huecos deben permanecer inmutables",
                )
            ],
        )
    validate_plan(proposed, catalog, limits)
    options = EffectiveGenerationOptions.model_validate(redistribution.options["request"])
    report = validate_plan_geometry(
        proposed,
        catalog,
        previous_plan=base,
        config=GeometryConfig(
            min_aisle_mm=options.min_aisle_mm,
            door_clearance_mm=options.door_clearance_mm,
        ),
    )
    if not report.valid:
        issues = [
            ValidationIssue(
                code=violation.code,
                path=f"alternative.hardViolations.{index}",
                message=violation.message,
            )
            for index, violation in enumerate(report.hard_violations)
        ]
        raise PlanValidationError(
            "la alternativa no supera la revalidación geométrica",
            issues,
        )

    catalog_map = CatalogRepository(session).ensure(catalog)
    version, created = plan_repository.create_child_version(
        plan_id=context.plan_id,
        base_version_id=redistribution.plan_version_id,
        plan=proposed,
        catalog_map=catalog_map,
        note=f"Aceptada alternativa {alternative.id}",
    )
    accepted = repository.mark_accepted(alternative.id)
    session.commit()
    return AlternativeAcceptResponse(
        alternative_id=accepted.id,
        version=version,
        created=created,
    )
