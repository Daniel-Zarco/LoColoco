import json
import logging
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast
from uuid import UUID

from locoloco_domain.catalog import Catalog
from locoloco_domain.entities import (
    JobEntity,
    RedistributionEntity,
)
from locoloco_domain.plan import PlanDocument
from locoloco_geometry.models import GeometryConfig
from locoloco_persistence.demo_cleanup import cleanup_demo_sessions
from locoloco_persistence.jobs import (
    AlternativeMoveWrite,
    AlternativeWrite,
    JobQueueRepository,
    RedistributionRepository,
)
from locoloco_persistence.repositories import PlanRepository
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from locoloco_persistence import check_database, create_database_engine
from locoloco_solver import (
    CandidateLimits,
    CandidateMode,
    CandidateOptions,
    SolverOptions,
    SolverResult,
)
from locoloco_solver import (
    __version__ as solver_version,
)
from locoloco_worker.config import WorkerSettings

logger = logging.getLogger("locoloco.worker")

DEFAULT_POLL_SECONDS = 5
STARTUP_ATTEMPTS = 5
STARTUP_RETRY_SECONDS = 2
ProcessOutcome = Literal[
    "succeeded",
    "discarded",
    "cancelled",
    "timeout",
    "error",
    "stopped",
    "missing",
    "not_owned",
]


@dataclass(frozen=True)
class SolverProcessResult:
    outcome: str
    result: SolverResult | None = None
    error: str | None = None


def utcnow() -> datetime:
    return datetime.now(UTC)


def wait_for_database(
    engine: Engine,
    attempts: int = STARTUP_ATTEMPTS,
    retry_seconds: int = STARTUP_RETRY_SECONDS,
) -> bool:
    for attempt in range(1, attempts + 1):
        try:
            check_database(engine)
        except SQLAlchemyError:
            if attempt == attempts:
                logger.exception("Database is unavailable; worker cannot start")
                return False
            logger.warning("Database not ready (attempt %s/%s)", attempt, attempts)
            time.sleep(retry_seconds)
            continue
        return True
    return False


def _terminate(process: subprocess.Popen[bytes]) -> None:
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def run_solver_process(
    payload: dict[str, Any],
    hard_timeout_seconds: float,
    status_callback: Callable[[], str | None],
    command: list[str] | None = None,
) -> SolverProcessResult:
    with tempfile.TemporaryDirectory(prefix="locoloco-solver-") as directory:
        root = Path(directory)
        input_path = root / "input.json"
        output_path = root / "output.json"
        error_path = root / "stderr.log"
        input_path.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        resolved_command = command or [
            sys.executable,
            "-m",
            "locoloco_worker.solver_runner",
            str(input_path),
            str(output_path),
        ]
        with error_path.open("w", encoding="utf-8") as error_file:
            process = subprocess.Popen(
                resolved_command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=error_file,
            )
            started = time.monotonic()
            next_poll = started
            outcome = "completed"
            try:
                while process.poll() is None:
                    now = time.monotonic()
                    if now - started > hard_timeout_seconds:
                        _terminate(process)
                        outcome = "timeout"
                        break
                    if now >= next_poll:
                        status = status_callback()
                        if status != "running":
                            _terminate(process)
                            outcome = "cancelled" if status == "cancelled" else "stopped"
                            break
                        next_poll = now + 1.0
                    time.sleep(0.1)
            finally:
                if process.poll() is None:
                    _terminate(process)

        error = error_path.read_text(encoding="utf-8", errors="replace").strip()
        if outcome != "completed":
            return SolverProcessResult(outcome=outcome, error=error or None)
        if process.returncode != 0:
            return SolverProcessResult(
                outcome="error",
                error=error or f"el solver terminó con código {process.returncode}",
            )
        if not output_path.exists():
            return SolverProcessResult(
                outcome="error",
                error="el solver no generó un archivo de resultado",
            )
        try:
            result = SolverResult.model_validate_json(output_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            return SolverProcessResult(outcome="error", error=str(exc))
        return SolverProcessResult(outcome="completed", result=result)


def _solver_options(
    redistribution: RedistributionEntity,
) -> SolverOptions:
    payload = redistribution.options
    request = payload["request"]
    limits = payload.get("candidateLimits", {})
    return SolverOptions(
        candidates=CandidateOptions(
            room_ids=list(payload["roomIds"]),
            mode=cast(CandidateMode, redistribution.mode),
            rotations=list(request["allowRotationDeg"]),
            preserve_room_function=bool(request["preserveRoomFunction"]),
            geometry_config=GeometryConfig(
                min_aisle_mm=int(request["minAisleMm"]),
                door_clearance_mm=int(request["doorClearanceMm"]),
                # A passage uses the same configured clear width as the
                # room-to-room aisle; it is not a fixed 800 mm square.
                passage_clearance_mm=int(request["minAisleMm"]),
            ),
            limits=CandidateLimits(
                max_rooms=int(limits.get("maxRooms", 10)),
                max_items=int(limits.get("maxItems", 50)),
                max_candidates_per_item=int(limits.get("maxCandidatesPerItem", 30)),
                max_total_candidates=int(limits.get("maxTotalCandidates", 600)),
            ),
        ),
        alternatives=int(request["alternatives"]),
        min_diversity_mm=int(request["minDiversityMm"]),
        time_limit_seconds=float(request["maxSolveSeconds"]),
        random_seed=int(request["seed"]),
        max_validation_retries=40,
    )


def _load_catalog(settings: WorkerSettings) -> Catalog:
    return Catalog.model_validate_json(Path(settings.catalog_path).read_text(encoding="utf-8"))


def _apply_additional_locks(
    plan: PlanDocument,
    redistribution: RedistributionEntity,
) -> PlanDocument:
    locked = set(redistribution.options.get("lockedFurnitureIds", []))
    updated = plan.model_copy(deep=True)
    for item in updated.furniture:
        if item.id in locked:
            item.locked = True
    return updated


def _alternative_writes(
    result: SolverResult,
    room_ids: dict[str, UUID],
    furniture_ids: dict[str, UUID],
    furniture_locks: dict[str, bool],
    additional_locked: set[str],
) -> list[AlternativeWrite]:
    writes: list[AlternativeWrite] = []
    for rank, alternative in enumerate(result.alternatives, start=1):
        score = alternative.score
        weights = score.weights
        moves = [
            AlternativeMoveWrite(
                furniture_instance_id=furniture_ids[move.furniture_id],
                move_type=move.move_type,
                from_room_id=room_ids[move.from_room_id],
                to_room_id=room_ids[move.to_room_id],
                from_pose=move.from_pose.model_dump(by_alias=True, mode="json"),
                to_pose=move.to_pose.model_dump(by_alias=True, mode="json"),
                locked=(
                    furniture_locks.get(move.furniture_id, False)
                    or move.furniture_id in additional_locked
                ),
            )
            for move in alternative.moves
        ]
        writes.append(
            AlternativeWrite(
                rank=rank,
                score=score.total,
                score_breakdown={
                    "circulation": {
                        "raw": score.circulation,
                        "weight": weights.circulation,
                        "weighted": round(score.circulation * weights.circulation, 1),
                    },
                    "freeSpace": {
                        "raw": score.free_space,
                        "weight": weights.free_space,
                        "weighted": round(score.free_space * weights.free_space, 1),
                    },
                    "functionality": {
                        "raw": score.functionality,
                        "weight": weights.functionality,
                        "weighted": round(score.functionality * weights.functionality, 1),
                    },
                    "visualBalance": {
                        "raw": score.visual_balance,
                        "weight": weights.visual_balance,
                        "weighted": round(score.visual_balance * weights.visual_balance, 1),
                    },
                },
                proposed_snapshot=alternative.plan.model_dump(
                    by_alias=True,
                    mode="json",
                    exclude_none=True,
                ),
                validation_report=alternative.validation.model_dump(
                    by_alias=True,
                    mode="json",
                    exclude_none=True,
                ),
                solver_stats={
                    **result.stats.model_dump(by_alias=True, mode="json"),
                    "elapsedMs": result.elapsed_ms,
                    "objectiveValue": alternative.objective_value,
                    "solverAlternativeId": alternative.id,
                    "diversityFromPreviousMm": alternative.diversity_from_previous_mm,
                },
                moves=moves,
            )
        )
    return writes


def _result_error(result: SolverResult) -> tuple[str | None, dict[str, Any] | None]:
    if result.status == "complete":
        return None, None
    detail = {
        "reason": result.reason,
        "diagnostics": [
            diagnostic.model_dump(by_alias=True, mode="json") for diagnostic in result.diagnostics
        ],
    }
    if result.status == "partial":
        return "PARTIAL_RESULT", detail
    if result.reason == "TIMEOUT":
        return "TIMEOUT", detail
    return "INFEASIBLE", detail


def _finalize_success(
    session_factory: sessionmaker[Session],
    job_id: UUID,
    settings: WorkerSettings,
    redistribution: RedistributionEntity,
    result: SolverResult,
) -> bool:
    with session_factory() as session:
        plan_repository = PlanRepository(session)
        room_ids = plan_repository.room_id_map(redistribution.plan_version_id)
        furniture_ids = plan_repository.furniture_id_map(redistribution.plan_version_id)
        furniture_locks = plan_repository.furniture_lock_map(redistribution.plan_version_id)
        additional_locked = set(redistribution.options.get("lockedFurnitureIds", []))
        alternatives = _alternative_writes(
            result,
            room_ids,
            furniture_ids,
            furniture_locks,
            additional_locked,
        )
        error_code, error_detail = _result_error(result)
        return JobQueueRepository(session).finalize_success(
            job_id=job_id,
            worker_id=settings.worker_id,
            result_status=result.status,
            error_code=error_code,
            error_detail=error_detail,
            alternatives=alternatives,
            now=utcnow(),
        )


def _record_failure(
    session_factory: sessionmaker[Session],
    job_id: UUID,
    settings: WorkerSettings,
    code: str,
    message: str,
    retry: bool,
) -> str | None:
    with session_factory() as session:
        return JobQueueRepository(session).fail_or_retry(
            job_id=job_id,
            worker_id=settings.worker_id,
            code=code,
            detail={"message": message[:1000]},
            now=utcnow(),
            backoff_seconds=settings.backoff_seconds,
            max_attempts=settings.max_attempts if retry else 0,
        )


def _poll_job(
    session_factory: sessionmaker[Session],
    job_id: UUID,
    settings: WorkerSettings,
    stop_event: threading.Event | None,
    state: dict[str, float],
) -> str | None:
    if stop_event is not None and stop_event.is_set():
        return "stopping"
    now = time.monotonic()
    with session_factory() as session:
        if now - state["heartbeat"] >= settings.heartbeat_seconds:
            state["heartbeat"] = now
            return JobQueueRepository(session).heartbeat(
                job_id,
                settings.worker_id,
                utcnow(),
            )
        job = RedistributionRepository(session).get_job(job_id)
        return job.status if job is not None else None


def process_claimed_job(
    session_factory: sessionmaker[Session],
    job_id: UUID,
    settings: WorkerSettings,
    stop_event: threading.Event | None = None,
) -> ProcessOutcome:
    with session_factory() as session:
        repository = RedistributionRepository(session)
        job: JobEntity | None = repository.get_job(job_id)
        if job is None:
            return "missing"
        if job.status == "cancelled":
            JobQueueRepository(session).finalize_cancelled(
                job_id,
                settings.worker_id,
                utcnow(),
            )
            return "cancelled"
        if job.status != "running" or job.locked_by != settings.worker_id:
            return "not_owned"
        redistribution = repository.get(job.ref_id)
        if redistribution is None:
            return "missing"
        try:
            plan = PlanRepository(session).get_document(redistribution.plan_version_id)
            options = _solver_options(redistribution)
        except (ValueError, KeyError) as exc:
            _record_failure(
                session_factory,
                job_id,
                settings,
                "INVALID_JOB",
                str(exc),
                retry=False,
            )
            return "error"
        plan = _apply_additional_locks(plan, redistribution)

    try:
        catalog = _load_catalog(settings)
    except (OSError, ValueError) as exc:
        _record_failure(
            session_factory,
            job_id,
            settings,
            "CATALOG_INVALID",
            str(exc),
            retry=False,
        )
        return "error"

    payload = {
        "plan": plan.model_dump(by_alias=True, mode="json"),
        "catalog": catalog.model_dump(by_alias=True, mode="json"),
        "options": options.model_dump(by_alias=True, mode="json"),
    }
    state = {"heartbeat": 0.0}
    hard_timeout = options.time_limit_seconds + settings.hard_timeout_margin_seconds
    try:
        process_result = run_solver_process(
            payload,
            hard_timeout,
            lambda: _poll_job(
                session_factory,
                job_id,
                settings,
                stop_event,
                state,
            ),
        )
    except Exception as exc:
        logger.exception("Solver subprocess failed for job %s", job_id)
        _record_failure(
            session_factory,
            job_id,
            settings,
            "INTERNAL",
            str(exc),
            retry=True,
        )
        return "error"
    if process_result.outcome == "completed" and process_result.result is not None:
        finalized = _finalize_success(
            session_factory,
            job_id,
            settings,
            redistribution,
            process_result.result,
        )
        return "succeeded" if finalized else "discarded"
    if process_result.outcome == "cancelled":
        with session_factory() as session:
            JobQueueRepository(session).finalize_cancelled(
                job_id,
                settings.worker_id,
                utcnow(),
            )
        return "cancelled"
    if process_result.outcome in {"stopped", "missing", "not_owned"}:
        if stop_event is not None and stop_event.is_set():
            _record_failure(
                session_factory,
                job_id,
                settings,
                "WORKER_STOPPED",
                "el worker se detuvo durante la ejecución",
                retry=True,
            )
            return "stopped"
        return "not_owned"
    if process_result.outcome == "timeout":
        _record_failure(
            session_factory,
            job_id,
            settings,
            "TIMEOUT",
            "el subproceso del solver superó el tope duro",
            retry=False,
        )
        return "timeout"
    _record_failure(
        session_factory,
        job_id,
        settings,
        "INTERNAL",
        process_result.error or "error desconocido del solver",
        retry=True,
    )
    return "error"


def process_next_job(
    session_factory: sessionmaker[Session],
    settings: WorkerSettings,
    stop_event: threading.Event | None = None,
) -> bool:
    with session_factory() as session:
        JobQueueRepository(session).recover_stale(
            utcnow(),
            settings.job_lock_timeout_seconds,
            settings.max_attempts,
        )
    with session_factory() as session:
        job_id = JobQueueRepository(session).claim_next(
            settings.worker_id,
            utcnow(),
        )
    if job_id is None:
        return False
    outcome = process_claimed_job(
        session_factory,
        job_id,
        settings,
        stop_event,
    )
    logger.info("Job %s finished with outcome %s", job_id, outcome)
    return True


def run_worker(
    engine: Engine,
    poll_seconds: int,
    stop_event: threading.Event | None = None,
    settings: WorkerSettings | None = None,
) -> int:
    stop = stop_event or threading.Event()
    resolved = settings or WorkerSettings.from_env()
    if resolved.poll_seconds != poll_seconds:
        resolved = WorkerSettings(
            database_url=resolved.database_url,
            catalog_path=resolved.catalog_path,
            worker_id=resolved.worker_id,
            poll_seconds=poll_seconds,
            job_lock_timeout_seconds=resolved.job_lock_timeout_seconds,
            heartbeat_seconds=resolved.heartbeat_seconds,
            backoff_seconds=resolved.backoff_seconds,
            max_attempts=resolved.max_attempts,
            hard_timeout_margin_seconds=resolved.hard_timeout_margin_seconds,
            demo_cleanup_ttl_hours=resolved.demo_cleanup_ttl_hours,
            demo_cleanup_interval_seconds=resolved.demo_cleanup_interval_seconds,
        )

    if not wait_for_database(engine):
        return 1

    session_factory = sessionmaker(
        bind=engine,
        class_=Session,
        expire_on_commit=False,
    )
    logger.info(
        "LoColoco worker ready (solver=%s, worker_id=%s)",
        solver_version,
        resolved.worker_id,
    )

    def run_demo_cleanup() -> None:
        try:
            with session_factory() as session:
                deleted = cleanup_demo_sessions(
                    session,
                    ttl_hours=resolved.demo_cleanup_ttl_hours,
                )
            if deleted:
                logger.info("Removed %s inactive demo clones", deleted)
        except Exception:
            logger.exception("Demo cleanup failed; worker will retry later")

    run_demo_cleanup()
    next_cleanup = time.monotonic() + resolved.demo_cleanup_interval_seconds
    while not stop.is_set():
        try:
            processed = process_next_job(session_factory, resolved, stop)
        except SQLAlchemyError:
            logger.exception("Worker database error")
            processed = False
        except Exception:
            logger.exception("Worker job error")
            processed = False
        if time.monotonic() >= next_cleanup:
            run_demo_cleanup()
            next_cleanup = time.monotonic() + resolved.demo_cleanup_interval_seconds
        if not processed and stop.wait(poll_seconds):
            break
    logger.info("LoColoco worker stopped")
    return 0


def main() -> int:
    logging.basicConfig(
        level=os.getenv("LOCOLOCO_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    settings = WorkerSettings.from_env()
    engine = create_database_engine(settings.database_url)
    stop_event = threading.Event()

    def request_shutdown(signum: int, _frame: object) -> None:
        logger.info("Received signal %s; stopping worker", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)

    return run_worker(engine, settings.poll_seconds, stop_event, settings)


if __name__ == "__main__":
    raise SystemExit(main())
