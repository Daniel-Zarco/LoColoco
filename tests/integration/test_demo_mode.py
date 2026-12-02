from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from locoloco_api.config import Settings
from locoloco_api.main import create_app
from locoloco_persistence.demo_cleanup import cleanup_demo_sessions
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "data/catalog/furniture-catalog.json"
ADMIN_HEADERS = {"X-Admin-Token": "test-admin-token"}
DEMO_HEADERS = {"X-Demo-Session": "a" * 32}


def demo_client(database_url: str, engine: Engine) -> TestClient:
    settings = Settings(
        database_url=database_url,
        catalog_path=str(CATALOG),
        demo_mode=True,
        demo_admin_token="test-admin-token",
    )
    return TestClient(create_app(settings=settings, database_engine=engine))


def seed_template(client: TestClient, sample_plan_data: dict[str, Any]) -> dict[str, Any]:
    project = client.post(
        "/api/v1/projects",
        json={"name": "Viviendas de ejemplo"},
        headers=ADMIN_HEADERS,
    )
    assert project.status_code == 201, project.text
    imported = client.post(
        f"/api/v1/projects/{project.json()['id']}/plans/import",
        json=sample_plan_data,
        headers=ADMIN_HEADERS,
    )
    assert imported.status_code == 201, imported.text
    return project.json()


def test_demo_session_clones_template_and_hides_the_original(
    migrated_database: str,
    test_engine: Engine,
    sample_plan_data: dict[str, Any],
) -> None:
    client = demo_client(migrated_database, test_engine)
    template = seed_template(client, sample_plan_data)

    missing = client.get("/api/v1/projects")
    assert missing.status_code == 401

    projects = client.get("/api/v1/projects", headers=DEMO_HEADERS)
    assert projects.status_code == 200
    cloned = projects.json()
    assert len(cloned) == 1
    assert cloned[0]["id"] != template["id"]
    assert cloned[0]["name"] == "Viviendas de ejemplo"

    original = client.get(f"/api/v1/projects/{template['id']}", headers=DEMO_HEADERS)
    assert original.status_code == 404

    created = client.post(
        "/api/v1/projects",
        json={"name": "No permitido"},
        headers=DEMO_HEADERS,
    )
    assert created.status_code == 403

    imported_again = client.post(
        f"/api/v1/projects/{cloned[0]['id']}/plans/import",
        json=sample_plan_data,
        headers=DEMO_HEADERS,
    )
    assert imported_again.status_code == 403

    admin_projects = client.get("/api/v1/projects", headers=ADMIN_HEADERS)
    assert admin_projects.status_code == 200
    assert {item["id"] for item in admin_projects.json()} == {
        template["id"],
        cloned[0]["id"],
    }


def test_demo_session_clone_is_idempotent(
    migrated_database: str,
    test_engine: Engine,
    sample_plan_data: dict[str, Any],
) -> None:
    client = demo_client(migrated_database, test_engine)
    seed_template(client, sample_plan_data)

    first = client.get("/api/v1/projects", headers=DEMO_HEADERS)
    second = client.get("/api/v1/projects", headers=DEMO_HEADERS)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()


def test_demo_session_allows_only_one_active_optimization(
    migrated_database: str,
    test_engine: Engine,
    sample_plan_data: dict[str, Any],
) -> None:
    client = demo_client(migrated_database, test_engine)
    seed_template(client, sample_plan_data)
    project = client.get("/api/v1/projects", headers=DEMO_HEADERS).json()[0]
    plan = client.get(f"/api/v1/projects/{project['id']}", headers=DEMO_HEADERS).json()["plans"][0]
    version = client.get(f"/api/v1/plans/{plan['id']}", headers=DEMO_HEADERS).json()["headVersion"][
        "id"
    ]
    payload = {
        "planVersionId": version,
        "mode": "redistribute",
        "roomIds": ["room_living"],
        "lockedFurnitureIds": [],
        "options": {"alternatives": 1, "maxSolveSeconds": 30, "seed": 42},
    }

    first = client.post("/api/v1/redistributions", json=payload, headers=DEMO_HEADERS)
    second = client.post("/api/v1/redistributions", json=payload, headers=DEMO_HEADERS)

    assert first.status_code == 202
    assert second.status_code == 429


def test_demo_rejects_invalid_tokens_and_enforces_global_queue(
    migrated_database: str,
    test_engine: Engine,
    sample_plan_data: dict[str, Any],
) -> None:
    client = demo_client(migrated_database, test_engine)
    seed_template(client, sample_plan_data)
    invalid = client.get(
        "/api/v1/projects",
        headers={"X-Demo-Session": "short"},
    )
    assert invalid.status_code == 401

    def version_for(token: str) -> str:
        headers = {"X-Demo-Session": token}
        projects = client.get("/api/v1/projects", headers=headers).json()
        project = projects[0]
        plan = client.get(f"/api/v1/projects/{project['id']}", headers=headers).json()["plans"][0]
        return client.get(f"/api/v1/plans/{plan['id']}", headers=headers).json()["headVersion"][
            "id"
        ]

    tokens = ["a" * 32, "b" * 32, "c" * 32]
    versions = [version_for(token) for token in tokens]
    for token, version in zip(tokens[:2], versions[:2], strict=True):
        response = client.post(
            "/api/v1/redistributions",
            json={
                "planVersionId": version,
                "mode": "redistribute",
                "roomIds": ["room_living"],
                "options": {"alternatives": 1, "maxSolveSeconds": 30, "seed": 42},
            },
            headers={"X-Demo-Session": token},
        )
        assert response.status_code == 202

    third = client.post(
        "/api/v1/redistributions",
        json={
            "planVersionId": versions[2],
            "mode": "redistribute",
            "roomIds": ["room_living"],
            "options": {"alternatives": 1, "maxSolveSeconds": 30, "seed": 42},
        },
        headers={"X-Demo-Session": tokens[2]},
    )
    assert third.status_code == 429


def test_demo_cleanup_skips_template_and_active_sessions(
    migrated_database: str,
    test_engine: Engine,
    sample_plan_data: dict[str, Any],
) -> None:
    client = demo_client(migrated_database, test_engine)
    template = seed_template(client, sample_plan_data)
    project = client.get("/api/v1/projects", headers=DEMO_HEADERS).json()[0]
    plan = client.get(f"/api/v1/projects/{project['id']}", headers=DEMO_HEADERS).json()["plans"][0]
    version = client.get(f"/api/v1/plans/{plan['id']}", headers=DEMO_HEADERS).json()["headVersion"][
        "id"
    ]
    job = client.post(
        "/api/v1/redistributions",
        json={
            "planVersionId": version,
            "mode": "redistribute",
            "roomIds": ["room_living"],
            "options": {"alternatives": 1, "maxSolveSeconds": 30, "seed": 42},
        },
        headers=DEMO_HEADERS,
    )
    assert job.status_code == 202

    factory = sessionmaker(bind=test_engine, class_=Session, expire_on_commit=False)
    future = datetime.now(UTC) + timedelta(days=2)
    with factory() as session:
        # The queued job protects the session even when the simulated clock is
        # beyond the TTL.
        assert cleanup_demo_sessions(session, ttl_hours=24, now=future) == 0
        count = session.execute(
            text("SELECT count(*) FROM projects WHERE id = :project"),
            {"project": project["id"]},
        ).scalar_one()
        assert count == 1
        session.execute(text("UPDATE jobs SET status = 'failed'"))
        session.commit()

    with factory() as session:
        assert cleanup_demo_sessions(session, ttl_hours=24, now=future) == 1
        remaining = {str(row[0]) for row in session.execute(text("SELECT id FROM projects")).all()}
    assert remaining == {template["id"]}
