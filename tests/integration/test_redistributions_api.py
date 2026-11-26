import copy
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from locoloco_api.config import Settings
from locoloco_api.main import create_app
from locoloco_domain.canonical import content_hash
from locoloco_domain.plan import PlanDocument
from locoloco_persistence.jobs import JobQueueRepository
from locoloco_persistence.models import Alternative, Job, Redistribution
from locoloco_worker import main as worker_main
from locoloco_worker.config import WorkerSettings
from locoloco_worker.main import (
    process_claimed_job,
    process_next_job,
    utcnow,
)
from sqlalchemy import func, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "data/catalog/furniture-catalog.json"


@pytest.fixture
def session_factory(test_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=test_engine, class_=Session, expire_on_commit=False)


@pytest.fixture
def worker_settings(migrated_database: str) -> WorkerSettings:
    return WorkerSettings(
        database_url=migrated_database,
        catalog_path=str(CATALOG),
        worker_id="worker-test",
        poll_seconds=0,
        job_lock_timeout_seconds=30,
        heartbeat_seconds=5,
        backoff_seconds=0,
        max_attempts=2,
        hard_timeout_margin_seconds=30,
    )


def create_project(client: TestClient, name: str = "Proyecto P4") -> dict[str, Any]:
    response = client.post("/api/v1/projects", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def import_plan(
    client: TestClient,
    project_id: str,
    data: dict[str, Any],
) -> dict[str, Any]:
    response = client.post(
        f"/api/v1/projects/{project_id}/plans/import",
        json=data,
    )
    assert response.status_code == 201, response.text
    return response.json()


def import_reference(
    client: TestClient,
    reference_plan_data: dict[str, Any],
) -> dict[str, Any]:
    project = create_project(client)
    imported = import_plan(client, project["id"], reference_plan_data)
    return {
        "project": project,
        "plan": imported["plan"],
        "version": imported["version"],
    }


def job_payload(
    version_id: str,
    room_ids: list[str] | None = None,
    mode: str = "redistribute",
    alternatives: int = 2,
    min_diversity_mm: int = 300,
    max_solve_seconds: int = 20,
) -> dict[str, Any]:
    return {
        "planVersionId": version_id,
        "mode": mode,
        "roomIds": room_ids or ["room_living"],
        "lockedFurnitureIds": [],
        "options": {
            "alternatives": alternatives,
            "profile": "balanced",
            "allowRotationDeg": [0, 90, 180, 270],
            "minAisleMm": 600,
            "doorClearanceMm": 800,
            "minDiversityMm": min_diversity_mm,
            "keepItemsInRoom": True,
            "preserveRoomFunction": True,
            "maxSolveSeconds": max_solve_seconds,
            "seed": 42,
        },
    }


def create_job(
    client: TestClient,
    version_id: str,
    **overrides: Any,
) -> dict[str, Any]:
    payload = job_payload(version_id, **overrides)
    response = client.post("/api/v1/redistributions", json=payload)
    assert response.status_code == 202, response.text
    return response.json()


def claim_job(
    session_factory: sessionmaker[Session],
    worker_id: str,
) -> UUID | None:
    with session_factory() as session:
        return JobQueueRepository(session).claim_next(worker_id, utcnow())


def job_state(client: TestClient, redistribution_id: str) -> dict[str, Any]:
    response = client.get(f"/api/v1/redistributions/{redistribution_id}")
    assert response.status_code == 200, response.text
    return response.json()


def test_redistribution_lifecycle_and_acceptance(
    client: TestClient,
    session_factory: sessionmaker[Session],
    worker_settings: WorkerSettings,
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    response = client.post(
        "/api/v1/redistributions",
        json=job_payload(imported["version"]["id"]),
        headers={"Idempotency-Key": "lifecycle-key"},
    )
    assert response.status_code == 202
    created = response.json()
    assert created["status"] == "queued"
    assert created["pollAfterMs"] == 1000
    redistribution_id = created["redistributionId"]

    queued = job_state(client, redistribution_id)
    assert queued["status"] == "queued"
    assert queued["resultStatus"] is None
    assert queued["progress"] == 0
    assert (
        client.get(f"/api/v1/redistributions/{redistribution_id}/alternatives").status_code == 409
    )

    assert process_next_job(session_factory, worker_settings) is True
    finished = job_state(client, redistribution_id)
    assert finished["status"] == "succeeded"
    assert finished["resultStatus"] == "complete"
    assert finished["progress"] == 100
    assert finished["attempts"] == 1
    assert finished["errorCode"] is None
    assert finished["startedAt"] is not None
    assert finished["finishedAt"] is not None

    alternatives_response = client.get(f"/api/v1/redistributions/{redistribution_id}/alternatives")
    assert alternatives_response.status_code == 200
    alternatives = alternatives_response.json()
    assert len(alternatives) == 2
    assert [alternative["rank"] for alternative in alternatives] == [1, 2]
    assert alternatives[0]["score"] >= alternatives[1]["score"]
    assert all(alternative["validation"]["valid"] for alternative in alternatives)
    assert alternatives[0]["moves"]
    assert alternatives[0]["proposedSnapshot"]["id"] == reference_plan_data["id"]
    assert len(alternatives[0]["proposedSnapshot"]["rooms"]) == len(reference_plan_data["rooms"])
    assert len(alternatives[0]["proposedSnapshot"]["furniture"]) == len(
        reference_plan_data["furniture"]
    )
    assert all(
        sum(component["weighted"] for component in alternative["scoreBreakdown"].values())
        == pytest.approx(alternative["score"], abs=0.2)
        for alternative in alternatives
    )

    detail = client.get(f"/api/v1/alternatives/{alternatives[0]['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == alternatives[0]["id"]
    with session_factory() as session:
        stored = session.get(Alternative, UUID(alternatives[0]["id"]))
        assert stored is not None
        stored_snapshot = PlanDocument.model_validate(stored.proposed_snapshot)
        response_snapshot = PlanDocument.model_validate(alternatives[0]["proposedSnapshot"])
        assert content_hash(response_snapshot) == content_hash(stored_snapshot)

    accepted = client.post(f"/api/v1/alternatives/{alternatives[0]['id']}/accept")
    assert accepted.status_code == 201, accepted.text
    accepted_body = accepted.json()
    assert accepted_body["created"] is True
    assert accepted_body["version"]["versionNo"] == 2
    assert accepted_body["version"]["parentVersionId"] == imported["version"]["id"]
    accepted_document = PlanDocument.model_validate(
        client.get(f"/api/v1/plan-versions/{accepted_body['version']['id']}").json()
    )
    assert content_hash(accepted_document) == content_hash(stored_snapshot)

    accepted_detail = client.get(f"/api/v1/alternatives/{alternatives[0]['id']}")
    assert accepted_detail.json()["status"] == "accepted"
    head = client.get(f"/api/v1/plans/{imported['plan']['id']}").json()["headVersion"]
    assert head["id"] == accepted_body["version"]["id"]

    stale = client.post(f"/api/v1/alternatives/{alternatives[1]['id']}/accept")
    assert stale.status_code == 409
    assert stale.json()["code"] == "CONFLICT"

    duplicate = client.post(f"/api/v1/alternatives/{alternatives[0]['id']}/accept")
    assert duplicate.status_code == 409
    cancel_finished = client.post(f"/api/v1/redistributions/{redistribution_id}/cancel")
    assert cancel_finished.status_code == 409

    versions = client.get(f"/api/v1/plans/{imported['plan']['id']}/versions")
    assert [version["versionNo"] for version in versions.json()] == [1, 2]
    base = client.get(f"/api/v1/plan-versions/{imported['version']['id']}")
    assert base.status_code == 200
    child = client.get(f"/api/v1/plan-versions/{accepted_body['version']['id']}")
    assert child.status_code == 200


def test_swap_between_two_rooms_creates_valid_versions(
    client: TestClient,
    session_factory: sessionmaker[Session],
    worker_settings: WorkerSettings,
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    created = create_job(
        client,
        imported["version"]["id"],
        room_ids=["room_bed_1", "room_bed_2"],
        mode="swap",
        alternatives=2,
    )

    assert process_next_job(session_factory, worker_settings) is True

    state = job_state(client, created["redistributionId"])
    assert state["status"] == "succeeded"
    assert state["mode"] == "swap"
    assert state["resultStatus"] == "complete"
    assert state["options"]["keepItemsInRoom"] is False
    alternatives = client.get(
        f"/api/v1/redistributions/{created['redistributionId']}/alternatives"
    ).json()
    assert len(alternatives) == 2

    original = {item["id"]: item for item in reference_plan_data["furniture"]}
    destinations = {"room_bed_1": "room_bed_2", "room_bed_2": "room_bed_1"}
    selected = {
        item_id
        for item_id, item in original.items()
        if not item["locked"] and item["roomId"] in destinations
    }
    locked = {item_id for item_id, item in original.items() if item["locked"]}
    assert selected
    for alternative in alternatives:
        assert alternative["validation"]["valid"] is True
        assert alternative["validation"]["hard_violations"] == []
        proposed = {item["id"]: item for item in alternative["proposedSnapshot"]["furniture"]}
        assert set(proposed) == set(original)
        for item_id, before in original.items():
            after = proposed[item_id]
            assert after["catalogId"] == before["catalogId"]
            assert after["pose"]["widthMm"] == before["pose"]["widthMm"]
            assert after["pose"]["depthMm"] == before["pose"]["depthMm"]
            assert after["heightMm"] == before["heightMm"]
            assert after["locked"] == before["locked"]
            if item_id in locked:
                assert after["roomId"] == before["roomId"]
                assert after["pose"] == before["pose"]
            elif item_id in selected:
                assert after["roomId"] == destinations[before["roomId"]]
            else:
                assert after["roomId"] == before["roomId"]
                assert after["pose"] == before["pose"]

        moves = {move["furnitureId"]: move for move in alternative["moves"]}
        assert set(moves) == selected
        assert not locked.intersection(moves)
        for item_id, move in moves.items():
            assert move["moveType"] == "swap"
            assert move["fromRoomId"] == original[item_id]["roomId"]
            assert move["toRoomId"] == destinations[original[item_id]["roomId"]]


def test_idempotency_same_content_different_json_order(
    client: TestClient,
    session_factory: sessionmaker[Session],
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    payload = job_payload(
        imported["version"]["id"],
        room_ids=["room_bed_1", "room_bed_2"],
        alternatives=1,
    )
    payload["lockedFurnitureIds"] = ["f_bed_1", "f_wardrobe_1"]
    reordered = {
        "options": dict(reversed(list(payload["options"].items()))),
        "lockedFurnitureIds": ["f_wardrobe_1", "f_bed_1"],
        "roomIds": ["room_bed_2", "room_bed_1"],
        "mode": "redistribute",
        "planVersionId": imported["version"]["id"],
    }
    reordered["options"]["allowRotationDeg"] = [270, 180, 90, 0]
    headers = {"Idempotency-Key": "same-key"}

    first = client.post("/api/v1/redistributions", json=payload, headers=headers)
    second = client.post("/api/v1/redistributions", json=reordered, headers=headers)

    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json() == second.json()
    state = job_state(client, first.json()["redistributionId"])
    assert state["status"] == "queued"
    assert state["resultStatus"] is None

    with session_factory() as session:
        rows = list(
            session.execute(
                select(Redistribution).where(Redistribution.idempotency_key == "same-key")
            ).scalars()
        )
    assert len(rows) == 1
    assert rows[0].request_hash is not None
    assert len(rows[0].request_hash) == 64


def test_idempotency_key_with_different_content_returns_conflict(
    client: TestClient,
    session_factory: sessionmaker[Session],
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    payload = job_payload(imported["version"]["id"], alternatives=1)
    headers = {"Idempotency-Key": "conflict-key"}

    first = client.post("/api/v1/redistributions", json=payload, headers=headers)
    assert first.status_code == 202
    changed = copy.deepcopy(payload)
    changed["options"]["alternatives"] = 2
    conflict = client.post("/api/v1/redistributions", json=changed, headers=headers)

    assert conflict.status_code == 409
    assert conflict.json()["code"] == "CONFLICT"
    assert conflict.json()["issues"][0]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert conflict.json()["issues"][0]["path"] == "Idempotency-Key"
    with session_factory() as session:
        count = session.execute(
            select(func.count())
            .select_from(Redistribution)
            .where(Redistribution.idempotency_key == "conflict-key")
        ).scalar_one()
    assert count == 1


def test_idempotency_same_key_concurrent_requests_return_one_job(
    client: TestClient,
    test_engine: Engine,
    migrated_database: str,
    session_factory: sessionmaker[Session],
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    payload = job_payload(imported["version"]["id"], alternatives=1)
    headers = {"Idempotency-Key": "concurrent-key"}
    settings = Settings(
        database_url=migrated_database,
        catalog_path=str(CATALOG),
    )
    app = create_app(settings=settings, database_engine=test_engine)
    barrier = threading.Barrier(2)

    def submit() -> Any:
        with TestClient(app) as concurrent_client:
            barrier.wait()
            return concurrent_client.post(
                "/api/v1/redistributions",
                json=payload,
                headers=headers,
            )

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(lambda _: submit(), range(2)))

    assert [response.status_code for response in responses] == [202, 202]
    assert responses[0].json() == responses[1].json()
    with session_factory() as session:
        count = session.execute(
            select(func.count())
            .select_from(Redistribution)
            .where(Redistribution.idempotency_key == "concurrent-key")
        ).scalar_one()
    assert count == 1


def test_cancel_queued_and_running_jobs(
    client: TestClient,
    session_factory: sessionmaker[Session],
    worker_settings: WorkerSettings,
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)

    queued = create_job(client, imported["version"]["id"], alternatives=1)
    cancel_queued = client.post(f"/api/v1/redistributions/{queued['redistributionId']}/cancel")
    assert cancel_queued.status_code == 202
    assert cancel_queued.json()["status"] == "cancelled"
    assert cancel_queued.json()["errorCode"] == "CANCELLED"
    assert process_next_job(session_factory, worker_settings) is False
    again = client.post(f"/api/v1/redistributions/{queued['redistributionId']}/cancel")
    assert again.status_code == 202
    assert (
        client.get(f"/api/v1/redistributions/{queued['redistributionId']}/alternatives").status_code
        == 409
    )

    running = create_job(client, imported["version"]["id"], alternatives=1)
    job_id = claim_job(session_factory, worker_settings.worker_id)
    assert job_id is not None
    cancel_running = client.post(f"/api/v1/redistributions/{running['redistributionId']}/cancel")
    assert cancel_running.status_code == 202
    assert cancel_running.json()["status"] == "cancelled"
    assert process_claimed_job(session_factory, job_id, worker_settings) == "cancelled"
    assert (
        client.get(
            f"/api/v1/redistributions/{running['redistributionId']}/alternatives"
        ).status_code
        == 409
    )


def test_worker_concurrency_claims_a_job_once(
    client: TestClient,
    session_factory: sessionmaker[Session],
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    create_job(client, imported["version"]["id"], alternatives=1)
    barrier = threading.Barrier(2)

    def claim(worker_id: str) -> UUID | None:
        barrier.wait()
        return claim_job(session_factory, worker_id)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                claim,
                ["worker-a", "worker-b"],
            )
        )

    assert len([result for result in results if result is not None]) == 1


def test_stale_job_recovery_and_retry_limit(
    client: TestClient,
    session_factory: sessionmaker[Session],
    worker_settings: WorkerSettings,
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    created = create_job(client, imported["version"]["id"], alternatives=1)
    first_job = claim_job(session_factory, "worker-a")
    assert first_job is not None

    with session_factory() as session:
        session.execute(
            update(Job).where(Job.id == first_job).values(locked_at=utcnow() - timedelta(minutes=2))
        )
        session.commit()

    with session_factory() as session:
        assert JobQueueRepository(session).recover_stale(utcnow(), 30, 2) == 1
    recovered = job_state(client, created["redistributionId"])
    assert recovered["status"] == "queued"
    assert recovered["attempts"] == 1

    second_job = claim_job(session_factory, "worker-b")
    assert second_job == first_job
    with session_factory() as session:
        session.execute(
            update(Job).where(Job.id == first_job).values(locked_at=utcnow() - timedelta(minutes=2))
        )
        session.commit()
    with session_factory() as session:
        assert JobQueueRepository(session).recover_stale(utcnow(), 30, 2) == 1

    failed = job_state(client, created["redistributionId"])
    assert failed["status"] == "failed"
    assert failed["attempts"] == 2
    assert failed["errorCode"] == "INTERNAL"
    with session_factory() as session:
        count = session.execute(
            select(func.count())
            .select_from(Alternative)
            .where(Alternative.redistribution_id == UUID(created["redistributionId"]))
        ).scalar_one()
    assert count == 0


def test_transient_failure_retries_twice_then_fails(
    client: TestClient,
    session_factory: sessionmaker[Session],
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    created = create_job(client, imported["version"]["id"], alternatives=1)
    job_id = claim_job(session_factory, "worker-a")
    assert job_id is not None

    with session_factory() as session:
        outcome = JobQueueRepository(session).fail_or_retry(
            job_id,
            "worker-a",
            "INTERNAL",
            {"message": "fallo transitorio"},
            utcnow(),
            backoff_seconds=0,
            max_attempts=2,
        )
    assert outcome == "queued"

    with session_factory() as session:
        claimed_again = JobQueueRepository(session).claim_next(
            "worker-b",
            utcnow() + timedelta(seconds=1),
        )
    assert claimed_again == job_id

    with session_factory() as session:
        outcome = JobQueueRepository(session).fail_or_retry(
            job_id,
            "worker-b",
            "INTERNAL",
            {"message": "segundo fallo"},
            utcnow(),
            backoff_seconds=0,
            max_attempts=2,
        )
    assert outcome == "failed"
    state = job_state(client, created["redistributionId"])
    assert state["status"] == "failed"
    assert state["attempts"] == 2
    assert state["errorCode"] == "INTERNAL"


def test_worker_catalog_error_and_hard_timeout_are_traced(
    client: TestClient,
    session_factory: sessionmaker[Session],
    worker_settings: WorkerSettings,
    reference_plan_data: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    imported = import_reference(client, reference_plan_data)
    catalog_failure = create_job(client, imported["version"]["id"], alternatives=1)
    bad_catalog = replace(worker_settings, catalog_path="missing-catalog.json")

    assert process_next_job(session_factory, bad_catalog) is True
    state = job_state(client, catalog_failure["redistributionId"])
    assert state["status"] == "failed"
    assert state["errorCode"] == "CATALOG_INVALID"
    assert state["lastError"]["message"]

    timeout_job = create_job(client, imported["version"]["id"], alternatives=1)
    monkeypatch.setattr(
        worker_main,
        "run_solver_process",
        lambda *_, **__: worker_main.SolverProcessResult(
            outcome="timeout",
            error="hard timeout",
        ),
    )
    assert process_next_job(session_factory, worker_settings) is True
    state = job_state(client, timeout_job["redistributionId"])
    assert state["status"] == "failed"
    assert state["errorCode"] == "TIMEOUT"


def test_worker_shutdown_requeues_running_job_for_restart(
    client: TestClient,
    session_factory: sessionmaker[Session],
    worker_settings: WorkerSettings,
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    created = create_job(client, imported["version"]["id"], alternatives=1)
    job_id = claim_job(session_factory, worker_settings.worker_id)
    assert job_id is not None
    stop_event = threading.Event()
    stop_event.set()

    assert (
        process_claimed_job(
            session_factory,
            job_id,
            worker_settings,
            stop_event,
        )
        == "stopped"
    )
    stopped = job_state(client, created["redistributionId"])
    assert stopped["status"] == "queued"
    assert stopped["attempts"] == 1
    assert stopped["lastError"]["code"] == "WORKER_STOPPED"

    assert process_next_job(session_factory, worker_settings) is True
    finished = job_state(client, created["redistributionId"])
    assert finished["status"] == "succeeded"
    assert finished["attempts"] == 2
    assert finished["resultStatus"] == "complete"


def test_infeasible_job_and_partial_diversity_mapping(
    client: TestClient,
    session_factory: sessionmaker[Session],
    worker_settings: WorkerSettings,
    reference_plan_data: dict[str, Any],
) -> None:
    infeasible_data = copy.deepcopy(reference_plan_data)
    shower = next(item for item in infeasible_data["furniture"] if item["id"] == "f_shower_bath_1")
    shower["pose"]["widthMm"] = 5_000
    project = create_project(client, "Proyecto infactible")
    imported = import_plan(client, project["id"], infeasible_data)
    infeasible = create_job(
        client,
        imported["version"]["id"],
        room_ids=["room_bath_1"],
        alternatives=1,
        max_solve_seconds=10,
    )
    assert process_next_job(session_factory, worker_settings) is True
    state = job_state(client, infeasible["redistributionId"])
    assert state["status"] == "succeeded"
    assert state["resultStatus"] == "infeasible"
    assert state["errorCode"] == "INFEASIBLE"
    assert state["errorDetail"]["reason"] == "NO_CANDIDATES"
    assert state["errorDetail"]["diagnostics"]
    alternatives = client.get(
        f"/api/v1/redistributions/{infeasible['redistributionId']}/alternatives"
    )
    assert alternatives.status_code == 200
    assert alternatives.json() == []

    project = create_project(client, "Proyecto parcial")
    imported = import_plan(client, project["id"], reference_plan_data)
    partial = create_job(
        client,
        imported["version"]["id"],
        alternatives=2,
        min_diversity_mm=10_000,
    )
    assert process_next_job(session_factory, worker_settings) is True
    state = job_state(client, partial["redistributionId"])
    assert state["status"] == "succeeded"
    assert state["resultStatus"] == "partial"
    assert state["errorCode"] == "PARTIAL_RESULT"
    assert state["errorDetail"]["reason"] == "NO_DIVERSE_SOLUTIONS"
    alternatives = client.get(f"/api/v1/redistributions/{partial['redistributionId']}/alternatives")
    assert len(alternatives.json()) == 1


def test_acceptance_revalidates_geometry(
    client: TestClient,
    session_factory: sessionmaker[Session],
    worker_settings: WorkerSettings,
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    created = create_job(client, imported["version"]["id"], alternatives=2)
    assert process_next_job(session_factory, worker_settings) is True
    alternatives = client.get(
        f"/api/v1/redistributions/{created['redistributionId']}/alternatives"
    ).json()
    alternative_id = UUID(alternatives[0]["id"])

    with session_factory() as session:
        row = session.get(Alternative, alternative_id)
        assert row is not None
        snapshot = copy.deepcopy(row.proposed_snapshot)
        sofa = next(item for item in snapshot["furniture"] if item["id"] == "f_sofa_living")
        sofa["pose"]["centerMm"] = [99_999, 1_000]
        row.proposed_snapshot = snapshot
        session.commit()

    response = client.post(
        f"/api/v1/alternatives/{alternative_id}/accept",
        json={"proposedSnapshot": reference_plan_data, "force": True},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert response.json()["issues"]
    head = client.get(f"/api/v1/plans/{imported['plan']['id']}").json()["headVersion"]
    assert head["id"] == imported["version"]["id"]


def test_api_validation_and_not_found(
    client: TestClient,
    reference_plan_data: dict[str, Any],
) -> None:
    imported = import_reference(client, reference_plan_data)
    version_id = imported["version"]["id"]

    swap_one = client.post(
        "/api/v1/redistributions",
        json=job_payload(version_id, room_ids=["room_living"], mode="swap"),
    )
    assert swap_one.status_code == 422

    swap_three = client.post(
        "/api/v1/redistributions",
        json=job_payload(
            version_id,
            room_ids=["room_bed_1", "room_bed_2", "room_bath_1"],
            mode="swap",
        ),
    )
    assert swap_three.status_code == 422

    unknown_room = client.post(
        "/api/v1/redistributions",
        json=job_payload(version_id, room_ids=["room_missing"]),
    )
    assert unknown_room.status_code == 422
    assert unknown_room.json()["code"] == "VALIDATION_ERROR"

    too_long = client.post(
        "/api/v1/redistributions",
        json=job_payload(version_id, max_solve_seconds=121),
    )
    assert too_long.status_code == 422

    missing = client.get("/api/v1/redistributions/00000000-0000-7000-8000-000000000000")
    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"
    assert (
        client.get("/api/v1/alternatives/00000000-0000-7000-8000-000000000000").status_code == 404
    )
