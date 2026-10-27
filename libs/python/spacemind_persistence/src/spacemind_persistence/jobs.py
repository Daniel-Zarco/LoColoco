from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID

from spacemind_domain.entities import (
    AlternativeEntity,
    AlternativeMoveEntity,
    JobEntity,
    JobStatus,
    MoveType,
    RedistributionEntity,
    RedistributionResultStatus,
)
from spacemind_domain.errors import ConflictError, NotFoundError, ValidationIssue
from spacemind_domain.ids import uuid7
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from spacemind_persistence.models import (
    Alternative as AlternativeRow,
)
from spacemind_persistence.models import (
    AlternativeMove as AlternativeMoveRow,
)
from spacemind_persistence.models import (
    FurnitureInstance,
    PlanVersion,
    Room,
)
from spacemind_persistence.models import (
    Job as JobRow,
)
from spacemind_persistence.models import (
    Redistribution as RedistributionRow,
)

TERMINAL_JOB_STATUSES = {"succeeded", "failed", "cancelled"}
MAX_JOB_ATTEMPTS = 2


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class AlternativeMoveWrite:
    furniture_instance_id: UUID
    move_type: str
    from_room_id: UUID
    to_room_id: UUID
    from_pose: dict[str, Any]
    to_pose: dict[str, Any]
    locked: bool


@dataclass(frozen=True)
class AlternativeWrite:
    rank: int
    score: float
    score_breakdown: dict[str, Any]
    proposed_snapshot: dict[str, Any]
    validation_report: dict[str, Any]
    solver_stats: dict[str, Any]
    moves: list[AlternativeMoveWrite]


@dataclass(frozen=True)
class AlternativeAcceptContext:
    alternative: AlternativeEntity
    redistribution: RedistributionEntity
    plan_id: UUID


def _job_entity(row: JobRow) -> JobEntity:
    return JobEntity.model_validate(row)


def _redistribution_entity(row: RedistributionRow) -> RedistributionEntity:
    return RedistributionEntity.model_validate(row)


def _alternative_entity(row: AlternativeRow) -> AlternativeEntity:
    return AlternativeEntity.model_validate(row)


class RedistributionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_idempotency(
        self,
        idempotency_key: str,
    ) -> tuple[RedistributionEntity, JobEntity] | None:
        redistribution = self.session.execute(
            select(RedistributionRow).where(RedistributionRow.idempotency_key == idempotency_key)
        ).scalar_one_or_none()
        if redistribution is None:
            return None
        job = self.session.execute(
            select(JobRow).where(JobRow.ref_id == redistribution.id)
        ).scalar_one_or_none()
        if job is None:
            raise ConflictError("la redistribución idempotente no tiene job asociado")
        return _redistribution_entity(redistribution), _job_entity(job)

    def _lock_idempotency_key(self, idempotency_key: str) -> None:
        bind = self.session.get_bind()
        if bind.dialect.name != "postgresql":
            return
        self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": idempotency_key},
        )

    def create(
        self,
        plan_version_id: UUID,
        mode: str,
        room_ids: list[UUID],
        options: dict[str, Any],
        request_hash: str,
        idempotency_key: str | None = None,
    ) -> tuple[RedistributionEntity, JobEntity]:
        if idempotency_key is not None:
            self._lock_idempotency_key(idempotency_key)
            existing = self.get_by_idempotency(idempotency_key)
            if existing is not None:
                existing_redistribution, _ = existing
                if existing_redistribution.request_hash != request_hash:
                    raise ConflictError(
                        "la Idempotency-Key ya se usó con un contenido diferente",
                        [
                            ValidationIssue(
                                code="IDEMPOTENCY_KEY_REUSED",
                                path="Idempotency-Key",
                                message=(
                                    "la clave ya está asociada a otra petición; "
                                    "usa una clave nueva para generar otro job"
                                ),
                            )
                        ],
                    )
                return existing

        now = utcnow()
        redistribution = RedistributionRow(
            id=uuid7(),
            plan_version_id=plan_version_id,
            mode=mode,
            room_ids=room_ids,
            options=options,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            created_at=now,
        )
        job = JobRow(
            id=uuid7(),
            type="redistribution",
            ref_id=redistribution.id,
            status="queued",
            progress=0,
            attempts=0,
            available_at=now,
            created_at=now,
            updated_at=now,
        )
        self.session.add(redistribution)
        self.session.flush()
        self.session.add(job)
        self.session.flush()
        return _redistribution_entity(redistribution), _job_entity(job)

    def get(self, redistribution_id: UUID) -> RedistributionEntity | None:
        row = self.session.get(RedistributionRow, redistribution_id)
        return _redistribution_entity(row) if row is not None else None

    def get_with_job(
        self,
        redistribution_id: UUID,
    ) -> tuple[RedistributionEntity, JobEntity] | None:
        redistribution = self.session.get(RedistributionRow, redistribution_id)
        if redistribution is None:
            return None
        job = self.session.execute(
            select(JobRow).where(JobRow.ref_id == redistribution_id)
        ).scalar_one_or_none()
        if job is None:
            return None
        return _redistribution_entity(redistribution), _job_entity(job)

    def get_job(self, job_id: UUID) -> JobEntity | None:
        row = self.session.get(JobRow, job_id)
        return _job_entity(row) if row is not None else None

    def get_job_for_redistribution(self, redistribution_id: UUID) -> JobEntity | None:
        row = self.session.execute(
            select(JobRow).where(JobRow.ref_id == redistribution_id)
        ).scalar_one_or_none()
        return _job_entity(row) if row is not None else None

    def cancel(self, redistribution_id: UUID) -> tuple[RedistributionEntity, JobEntity]:
        redistribution = self.session.execute(
            select(RedistributionRow)
            .where(RedistributionRow.id == redistribution_id)
            .with_for_update()
        ).scalar_one_or_none()
        if redistribution is None:
            raise NotFoundError(f"no existe la redistribución {redistribution_id}")
        job = self.session.execute(
            select(JobRow).where(JobRow.ref_id == redistribution_id).with_for_update()
        ).scalar_one_or_none()
        if job is None:
            raise NotFoundError(f"la redistribución {redistribution_id} no tiene job")
        if job.status in {"succeeded", "failed"}:
            raise ConflictError("el job ya terminó y no puede cancelarse")
        if job.status == "cancelled":
            return _redistribution_entity(redistribution), _job_entity(job)

        now = utcnow()
        job.status = "cancelled"
        job.progress = 100
        job.locked_at = None
        job.locked_by = None
        job.updated_at = now
        redistribution.error_code = "CANCELLED"
        redistribution.error_detail = {
            "code": "CANCELLED",
            "message": "la generación fue cancelada por el usuario",
        }
        redistribution.finished_at = now
        self.session.flush()
        return _redistribution_entity(redistribution), _job_entity(job)


class JobQueueRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def recover_stale(
        self,
        now: datetime,
        lock_timeout_seconds: int,
        max_attempts: int = MAX_JOB_ATTEMPTS,
    ) -> int:
        cutoff = now - timedelta(seconds=lock_timeout_seconds)
        stale_jobs = list(
            self.session.execute(
                select(JobRow)
                .where(
                    JobRow.status == "running",
                    JobRow.locked_at.is_not(None),
                    JobRow.locked_at < cutoff,
                )
                .with_for_update(skip_locked=True)
            ).scalars()
        )
        for job in stale_jobs:
            redistribution = self.session.get(RedistributionRow, job.ref_id)
            error = {
                "code": "STALE_JOB",
                "message": "el worker perdió el heartbeat y el job fue recuperado",
            }
            if job.attempts < max_attempts:
                job.status = "queued"
                job.progress = 0
                job.available_at = now
                job.locked_at = None
                job.locked_by = None
                job.last_error = error
            else:
                job.status = "failed"
                job.progress = 100
                job.locked_at = None
                job.locked_by = None
                job.last_error = error
                if redistribution is not None:
                    redistribution.error_code = "INTERNAL"
                    redistribution.error_detail = error
                    redistribution.finished_at = now
            job.updated_at = now
        self.session.commit()
        return len(stale_jobs)

    def claim_next(self, worker_id: str, now: datetime) -> UUID | None:
        job = self.session.execute(
            select(JobRow)
            .where(
                JobRow.status == "queued",
                JobRow.available_at <= now,
            )
            .order_by(JobRow.created_at, JobRow.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        ).scalar_one_or_none()
        if job is None:
            self.session.commit()
            return None

        job.status = "running"
        job.progress = 5
        job.attempts += 1
        job.locked_at = now
        job.locked_by = worker_id
        job.updated_at = now
        redistribution = self.session.get(RedistributionRow, job.ref_id)
        if redistribution is not None and redistribution.started_at is None:
            redistribution.started_at = now
        self.session.commit()
        return job.id

    def heartbeat(
        self,
        job_id: UUID,
        worker_id: str,
        now: datetime,
    ) -> JobStatus | None:
        job = self.session.get(JobRow, job_id)
        if job is None:
            self.session.commit()
            return None
        if job.status == "running" and job.locked_by == worker_id:
            job.locked_at = now
            job.updated_at = now
            job.progress = max(job.progress, 25)
        status = cast(JobStatus, job.status)
        self.session.commit()
        return status

    def finalize_success(
        self,
        job_id: UUID,
        worker_id: str,
        result_status: RedistributionResultStatus,
        error_code: str | None,
        error_detail: dict[str, Any] | None,
        alternatives: list[AlternativeWrite],
        now: datetime,
    ) -> bool:
        job = self.session.execute(
            select(JobRow).where(JobRow.id == job_id).with_for_update()
        ).scalar_one_or_none()
        if job is None or job.status != "running" or job.locked_by != worker_id:
            self.session.commit()
            return False
        redistribution = self.session.execute(
            select(RedistributionRow).where(RedistributionRow.id == job.ref_id).with_for_update()
        ).scalar_one()

        existing = self.session.execute(
            select(AlternativeRow.id)
            .where(AlternativeRow.redistribution_id == redistribution.id)
            .limit(1)
        ).scalar_one_or_none()
        if existing is None:
            for draft in alternatives:
                alternative = AlternativeRow(
                    id=uuid7(),
                    redistribution_id=redistribution.id,
                    rank=draft.rank,
                    score=draft.score,
                    score_breakdown=draft.score_breakdown,
                    status="proposed",
                    proposed_snapshot=draft.proposed_snapshot,
                    validation_report=draft.validation_report,
                    solver_stats=draft.solver_stats,
                    created_at=now,
                )
                self.session.add(alternative)
                self.session.flush()
                for move in draft.moves:
                    self.session.add(
                        AlternativeMoveRow(
                            id=uuid7(),
                            alternative_id=alternative.id,
                            furniture_instance_id=move.furniture_instance_id,
                            move_type=move.move_type,
                            from_room_id=move.from_room_id,
                            to_room_id=move.to_room_id,
                            from_pose=move.from_pose,
                            to_pose=move.to_pose,
                            locked=move.locked,
                        )
                    )

        job.status = "succeeded"
        job.progress = 100
        job.locked_at = None
        job.locked_by = None
        job.last_error = None
        job.updated_at = now
        redistribution.result_status = result_status
        redistribution.error_code = error_code
        redistribution.error_detail = error_detail
        redistribution.finished_at = now
        self.session.commit()
        return True

    def finalize_cancelled(
        self,
        job_id: UUID,
        worker_id: str,
        now: datetime,
    ) -> bool:
        job = self.session.execute(
            select(JobRow).where(JobRow.id == job_id).with_for_update()
        ).scalar_one_or_none()
        if job is None:
            self.session.commit()
            return False
        redistribution = self.session.get(RedistributionRow, job.ref_id)
        if job.status != "cancelled":
            return False
        job.progress = 100
        job.locked_at = None
        job.locked_by = None
        job.updated_at = now
        if redistribution is not None:
            redistribution.error_code = "CANCELLED"
            redistribution.error_detail = {
                "code": "CANCELLED",
                "message": "la generación fue cancelada durante la ejecución",
            }
            redistribution.finished_at = redistribution.finished_at or now
        self.session.commit()
        return True

    def fail_or_retry(
        self,
        job_id: UUID,
        worker_id: str,
        code: str,
        detail: dict[str, Any],
        now: datetime,
        backoff_seconds: int,
        max_attempts: int = MAX_JOB_ATTEMPTS,
    ) -> str | None:
        job = self.session.execute(
            select(JobRow).where(JobRow.id == job_id).with_for_update()
        ).scalar_one_or_none()
        if job is None or job.locked_by != worker_id:
            self.session.commit()
            return None
        redistribution = self.session.get(RedistributionRow, job.ref_id)
        if job.status == "cancelled":
            if redistribution is not None:
                redistribution.error_code = "CANCELLED"
                redistribution.error_detail = {
                    "code": "CANCELLED",
                    "message": "la generación fue cancelada durante la ejecución",
                }
                redistribution.finished_at = redistribution.finished_at or now
            self.session.commit()
            return "cancelled"
        if job.status != "running":
            self.session.commit()
            return job.status

        error = {"code": code, **detail}
        job.last_error = error
        if job.attempts < max_attempts:
            job.status = "queued"
            job.progress = 0
            job.available_at = now + timedelta(seconds=backoff_seconds)
            job.locked_at = None
            job.locked_by = None
            job.updated_at = now
            self.session.commit()
            return "queued"

        job.status = "failed"
        job.progress = 100
        job.locked_at = None
        job.locked_by = None
        job.updated_at = now
        if redistribution is not None:
            redistribution.error_code = code
            redistribution.error_detail = error
            redistribution.finished_at = now
        self.session.commit()
        return "failed"


class AlternativeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_redistribution(
        self,
        redistribution_id: UUID,
    ) -> list[AlternativeEntity]:
        rows = self.session.execute(
            select(AlternativeRow)
            .where(AlternativeRow.redistribution_id == redistribution_id)
            .order_by(AlternativeRow.rank)
        ).scalars()
        return [_alternative_entity(row) for row in rows]

    def get(self, alternative_id: UUID) -> AlternativeEntity | None:
        row = self.session.get(AlternativeRow, alternative_id)
        return _alternative_entity(row) if row is not None else None

    def get_for_accept(self, alternative_id: UUID) -> AlternativeAcceptContext | None:
        row = self.session.execute(
            select(AlternativeRow).where(AlternativeRow.id == alternative_id).with_for_update()
        ).scalar_one_or_none()
        if row is None:
            return None
        redistribution = self.session.get(RedistributionRow, row.redistribution_id)
        if redistribution is None:
            return None
        plan_version = self.session.get(PlanVersion, redistribution.plan_version_id)
        if plan_version is None:
            return None
        return AlternativeAcceptContext(
            alternative=_alternative_entity(row),
            redistribution=_redistribution_entity(redistribution),
            plan_id=plan_version.plan_id,
        )

    def mark_accepted(self, alternative_id: UUID) -> AlternativeEntity:
        row = self.session.execute(
            select(AlternativeRow).where(AlternativeRow.id == alternative_id).with_for_update()
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(f"no existe la alternativa {alternative_id}")
        if row.status != "proposed":
            raise ConflictError("la alternativa ya no está en estado proposed")
        row.status = "accepted"
        self.session.flush()
        return _alternative_entity(row)

    def get_moves(self, alternative_id: UUID) -> list[AlternativeMoveEntity]:
        alternative = self.session.get(AlternativeRow, alternative_id)
        if alternative is None:
            return []
        redistribution = self.session.get(RedistributionRow, alternative.redistribution_id)
        if redistribution is None:
            return []
        rooms = {
            room.id: room.canonical_id
            for room in self.session.execute(
                select(Room).where(Room.plan_version_id == redistribution.plan_version_id)
            ).scalars()
        }
        furniture = {
            item.id: item.canonical_id
            for item in self.session.execute(
                select(FurnitureInstance).where(
                    FurnitureInstance.plan_version_id == redistribution.plan_version_id
                )
            ).scalars()
        }
        rows = list(
            self.session.execute(
                select(AlternativeMoveRow).where(
                    AlternativeMoveRow.alternative_id == alternative_id
                )
            ).scalars()
        )
        rows.sort(key=lambda row: furniture[row.furniture_instance_id])
        return [
            AlternativeMoveEntity(
                id=row.id,
                alternative_id=row.alternative_id,
                furniture_id=furniture[row.furniture_instance_id],
                move_type=cast(MoveType, row.move_type),
                from_room_id=rooms[row.from_room_id],
                to_room_id=rooms[row.to_room_id],
                from_pose=row.from_pose,
                to_pose=row.to_pose,
                locked=row.locked,
            )
            for row in rows
        ]

    def count_for_redistribution(self, redistribution_id: UUID) -> int:
        return self.session.execute(
            select(func.count())
            .select_from(AlternativeRow)
            .where(AlternativeRow.redistribution_id == redistribution_id)
        ).scalar_one()
