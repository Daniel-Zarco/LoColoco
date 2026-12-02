from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, status
from locoloco_domain.canonical import payload_hash
from locoloco_domain.entities import JobEntity, RedistributionEntity
from locoloco_domain.errors import (
    NotFoundError,
    PlanValidationError,
    ScopeExceededError,
    ValidationIssue,
)
from locoloco_domain.validation import validate_plan
from locoloco_persistence.jobs import RedistributionRepository
from locoloco_persistence.repositories import PlanRepository

from locoloco_api.demo import (
    DemoAccessDep,
    active_jobs_for_owner,
    active_jobs_total,
    assert_redistribution_access,
    assert_version_access,
    demo_rate_limiter,
)
from locoloco_api.deps import CatalogDep, LimitsDep, SessionDep, SettingsDep
from locoloco_api.schemas import (
    EffectiveGenerationOptions,
    RedistributionCreateRequest,
    RedistributionCreateResponse,
    RedistributionState,
)

router = APIRouter(tags=["redistributions"])


def _canonical_ids(identifiers: list[str], canonical_to_id: dict[str, UUID]) -> list[str]:
    id_to_canonical = {
        str(identifier): canonical for canonical, identifier in canonical_to_id.items()
    }
    result: list[str] = []
    for identifier in identifiers:
        if identifier in canonical_to_id:
            result.append(identifier)
        else:
            canonical = id_to_canonical.get(identifier)
            if canonical is not None:
                result.append(canonical)
    return result


def _request_hash(
    plan_version_id: UUID,
    mode: str,
    room_ids: list[str],
    locked_furniture_ids: list[str],
    options: EffectiveGenerationOptions,
) -> str:
    options_payload = options.model_dump(
        by_alias=True,
        mode="json",
        exclude_none=True,
    )
    options_payload["allowRotationDeg"] = sorted(options_payload["allowRotationDeg"])
    return payload_hash(
        {
            "planVersionId": str(plan_version_id),
            "mode": mode,
            "roomIds": sorted(room_ids),
            "lockedFurnitureIds": sorted(locked_furniture_ids),
            "options": options_payload,
        }
    )


def _state(
    redistribution: RedistributionEntity,
    job: JobEntity,
) -> RedistributionState:
    payload = redistribution.options
    options = EffectiveGenerationOptions.model_validate(payload["request"])
    return RedistributionState(
        id=redistribution.id,
        job_id=job.id,
        plan_version_id=redistribution.plan_version_id,
        mode=redistribution.mode,
        room_ids=list(payload["roomIds"]),
        locked_furniture_ids=list(payload.get("lockedFurnitureIds", [])),
        options=options,
        status=job.status,
        progress=job.progress,
        attempts=job.attempts,
        result_status=redistribution.result_status,
        error_code=redistribution.error_code,
        error_detail=redistribution.error_detail,
        last_error=job.last_error,
        created_at=redistribution.created_at,
        started_at=redistribution.started_at,
        finished_at=redistribution.finished_at,
        updated_at=job.updated_at,
    )


@router.post(
    "/redistributions",
    response_model=RedistributionCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_redistribution(
    payload: RedistributionCreateRequest,
    session: SessionDep,
    settings: SettingsDep,
    catalog: CatalogDep,
    limits: LimitsDep,
    demo: DemoAccessDep,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key", max_length=128),
    ] = None,
) -> RedistributionCreateResponse:
    plan_repository = PlanRepository(session)
    version = plan_repository.get_version(payload.plan_version_id)
    assert_version_access(session, demo, payload.plan_version_id)
    plan = plan_repository.get_document(payload.plan_version_id)
    validate_plan(plan, catalog, limits)

    room_ids = plan_repository.room_id_map(payload.plan_version_id)
    furniture_ids = plan_repository.furniture_id_map(payload.plan_version_id)
    resolved_rooms, missing_rooms = plan_repository.resolve_room_ids(
        payload.plan_version_id,
        payload.room_ids,
    )
    resolved_furniture, missing_furniture = plan_repository.resolve_furniture_ids(
        payload.plan_version_id,
        payload.locked_furniture_ids,
    )
    issues = [
        ValidationIssue(
            code="UNKNOWN_ROOM",
            path="roomIds",
            message=f"la habitación {room_id} no pertenece a la versión",
        )
        for room_id in missing_rooms
    ]
    issues.extend(
        ValidationIssue(
            code="UNKNOWN_FURNITURE",
            path="lockedFurnitureIds",
            message=f"el mueble {furniture_id} no pertenece a la versión",
        )
        for furniture_id in missing_furniture
    )
    if len(set(resolved_rooms.values())) != len(payload.room_ids):
        issues.append(
            ValidationIssue(
                code="DUPLICATE_ROOM",
                path="roomIds",
                message="las habitaciones deben ser distintas",
            )
        )
    if len(set(resolved_furniture.values())) != len(payload.locked_furniture_ids):
        issues.append(
            ValidationIssue(
                code="DUPLICATE_FURNITURE",
                path="lockedFurnitureIds",
                message="los muebles bloqueados deben ser distintos",
            )
        )
    if issues:
        raise PlanValidationError("la petición referencia entidades no válidas", issues)

    canonical_rooms = _canonical_ids(payload.room_ids, room_ids)
    canonical_locked = _canonical_ids(payload.locked_furniture_ids, furniture_ids)
    if payload.mode == "swap" and len(canonical_rooms) != 2:
        raise PlanValidationError(
            "el modo swap requiere dos habitaciones",
            [
                ValidationIssue(
                    code="SWAP_ROOMS_REQUIRED",
                    path="roomIds",
                    message="selecciona exactamente dos habitaciones para swap",
                )
            ],
        )

    if settings.demo_mode and not demo.is_admin:
        assert demo.token is not None
        assert demo.owner_id is not None
        if not demo_rate_limiter.allow(
            f"job:{demo.token}",
            settings.demo_jobs_per_hour,
        ):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Demasiadas optimizaciones; espera antes de reintentar.",
            )
        if (
            active_jobs_for_owner(session, demo.owner_id) >= settings.demo_max_active_jobs
            or active_jobs_total(session) >= settings.demo_global_queue_limit
        ):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Ya hay una optimización en curso; espera a que termine.",
            )
    requested_solve = payload.options.max_solve_seconds or settings.default_solve_seconds
    if requested_solve > settings.max_solve_seconds:
        raise ScopeExceededError(
            "el tiempo de resolución supera el máximo configurado",
            [
                ValidationIssue(
                    code="SCOPE_EXCEEDED",
                    path="options.maxSolveSeconds",
                    message=(f"el máximo permitido es {settings.max_solve_seconds} segundos"),
                )
            ],
        )
    effective = EffectiveGenerationOptions(
        **payload.options.model_dump(
            exclude={
                "min_diversity_mm",
                "max_solve_seconds",
                "keep_items_in_room",
            },
        ),
        min_diversity_mm=payload.options.min_diversity_mm or settings.min_diversity_mm,
        max_solve_seconds=requested_solve,
        keep_items_in_room=(
            False if payload.mode == "swap" else payload.options.keep_items_in_room
        ),
    )
    options = {
        "request": effective.model_dump(by_alias=True, mode="json"),
        "roomIds": canonical_rooms,
        "lockedFurnitureIds": canonical_locked,
        "candidateLimits": {
            "maxRooms": settings.max_rooms_per_plan,
            "maxItems": settings.max_furniture_per_plan,
            # Render Free has 0.1 CPU. A focused candidate pool keeps the
            # CP-SAT model and conflict graph small without dropping any hard
            # geometric constraint.
            "maxCandidatesPerItem": settings.candidate_limit_per_item,
            "maxTotalCandidates": settings.candidate_limit_total,
        },
    }
    request_hash = _request_hash(
        payload.plan_version_id,
        payload.mode,
        canonical_rooms,
        canonical_locked,
        effective,
    )
    redistribution, job = RedistributionRepository(session).create(
        plan_version_id=version.id,
        mode=payload.mode,
        room_ids=[room_ids[identifier] for identifier in canonical_rooms],
        options=options,
        request_hash=request_hash,
        idempotency_key=idempotency_key,
    )
    session.commit()
    return RedistributionCreateResponse(
        job_id=job.id,
        redistribution_id=redistribution.id,
        status=job.status,
        poll_after_ms=settings.poll_after_ms,
    )


@router.get(
    "/redistributions/{redistribution_id}",
    response_model=RedistributionState,
)
def get_redistribution(
    redistribution_id: UUID,
    session: SessionDep,
    demo: DemoAccessDep,
) -> RedistributionState:
    assert_redistribution_access(session, demo, redistribution_id)
    pair = RedistributionRepository(session).get_with_job(redistribution_id)
    if pair is None:
        raise NotFoundError(f"no existe la redistribución {redistribution_id}")
    return _state(*pair)


@router.post(
    "/redistributions/{redistribution_id}/cancel",
    response_model=RedistributionState,
    status_code=status.HTTP_202_ACCEPTED,
)
def cancel_redistribution(
    redistribution_id: UUID,
    session: SessionDep,
    demo: DemoAccessDep,
) -> RedistributionState:
    assert_redistribution_access(session, demo, redistribution_id)
    pair = RedistributionRepository(session).cancel(redistribution_id)
    session.commit()
    return _state(*pair)
