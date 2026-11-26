import copy
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from locoloco_api.config import Settings
from locoloco_api.main import create_app
from locoloco_domain.canonical import content_hash
from locoloco_domain.plan import PlanDocument
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError

pytestmark = pytest.mark.integration

CATALOG = Path(__file__).resolve().parents[2] / "data/catalog/furniture-catalog.json"


def create_project(client: TestClient, name: str = "Proyecto P1") -> dict[str, Any]:
    response = client.post("/api/v1/projects", json={"name": name})
    assert response.status_code == 201
    project = response.json()
    assert project["isTest"] is False
    return project


def import_sample(client: TestClient, project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    response = client.post(f"/api/v1/projects/{project_id}/plans/import", json=data)
    assert response.status_code == 201, response.text
    return response.json()


def test_import_export_and_history(client: TestClient, sample_plan_data: dict[str, Any]) -> None:
    project = create_project(client)
    imported = import_sample(client, project["id"], sample_plan_data)
    plan = imported["plan"]
    version = imported["version"]

    assert plan["canonicalId"] == "plan_sample_3bed"
    assert version["versionNo"] == 1
    assert len(version["contentHash"]) == 64
    assert imported["validation"]["rooms"] == 8
    assert imported["validation"]["furniture"] == 36

    detail = client.get(f"/api/v1/plans/{plan['id']}")
    assert detail.status_code == 200
    assert detail.json()["headVersion"]["id"] == version["id"]

    versions = client.get(f"/api/v1/plans/{plan['id']}/versions")
    assert versions.status_code == 200
    assert [item["versionNo"] for item in versions.json()] == [1]

    canonical = client.get(f"/api/v1/plan-versions/{version['id']}")
    assert canonical.status_code == 200
    document = PlanDocument.model_validate(canonical.json())
    assert len(document.rooms) == 8
    assert len(document.furniture) == 36
    assert content_hash(document) == version["contentHash"]

    exported = client.get(f"/api/v1/plan-versions/{version['id']}/export")
    assert exported.status_code == 200
    assert exported.headers["content-disposition"].startswith("attachment;")
    exported_document = PlanDocument.model_validate(json.loads(exported.content))
    assert content_hash(exported_document) == version["contentHash"]

    validation = client.post(f"/api/v1/plan-versions/{version['id']}/validate")
    assert validation.status_code == 200
    assert validation.json()["valid"] is True
    assert validation.json()["contentHash"] == version["contentHash"]

    catalog = client.get("/api/v1/furniture-catalog")
    assert catalog.status_code == 200
    assert catalog.json()["catalogVersion"] == "2026.10"
    assert len(catalog.json()["items"]) == 26

    meta = client.get("/api/v1/meta")
    assert meta.status_code == 200
    assert meta.json()["limits"] == {
        "maxRoomsPerPlan": 10,
        "maxFurniturePerPlan": 50,
    }


def test_metadata_is_preserved_through_import_export_and_versions(
    client: TestClient, sample_plan_data: dict[str, Any]
) -> None:
    project = create_project(client)
    imported = import_sample(client, project["id"], sample_plan_data)
    plan_id = imported["plan"]["id"]
    base_id = imported["version"]["id"]

    canonical = client.get(f"/api/v1/plan-versions/{base_id}").json()
    assert canonical["metadata"]["source"] == "manual"
    assert canonical["metadata"]["createdAt"] == "2026-10-26T10:00:00Z"

    exported = json.loads(client.get(f"/api/v1/plan-versions/{base_id}/export").content)
    assert exported["metadata"] == canonical["metadata"]

    changed = copy.deepcopy(sample_plan_data)
    changed["metadata"]["notes"] = "Nota de la segunda versión"
    child = client.post(
        f"/api/v1/plans/{plan_id}/versions",
        json={"baseVersionId": base_id, "plan": changed},
    )
    assert child.status_code == 201, child.text
    child_version = child.json()["version"]
    assert child_version["contentHash"] != imported["version"]["contentHash"]
    assert child_version["parentVersionId"] == base_id

    child_canonical = client.get(f"/api/v1/plan-versions/{child_version['id']}").json()
    assert child_canonical["metadata"]["notes"] == "Nota de la segunda versión"
    assert child_canonical["metadata"]["source"] == "manual"
    assert "note" not in child_canonical
    assert "createdBy" not in child_canonical

    first_canonical = client.get(f"/api/v1/plan-versions/{base_id}").json()
    assert first_canonical["metadata"]["notes"] != ("Nota de la segunda versión")


def test_child_version_keeps_structure_and_tracks_parent(
    client: TestClient, sample_plan_data: dict[str, Any]
) -> None:
    project = create_project(client)
    imported = import_sample(client, project["id"], sample_plan_data)
    plan_id = imported["plan"]["id"]
    base_id = imported["version"]["id"]

    changed = copy.deepcopy(sample_plan_data)
    changed["furniture"][0]["pose"]["centerMm"] = [3100, 3400]
    child = client.post(
        f"/api/v1/plans/{plan_id}/versions",
        json={"baseVersionId": base_id, "plan": changed, "note": "Mover sofá"},
    )
    assert child.status_code == 201, child.text
    child_version = child.json()["version"]
    assert child_version["versionNo"] == 2
    assert child_version["parentVersionId"] == base_id
    assert child_version["contentHash"] != imported["version"]["contentHash"]
    assert child.json()["created"] is True

    history = client.get(f"/api/v1/plans/{plan_id}/versions")
    assert [item["versionNo"] for item in history.json()] == [1, 2]

    stale = client.post(
        f"/api/v1/plans/{plan_id}/versions",
        json={"baseVersionId": base_id, "plan": changed},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "CONFLICT"

    structural = copy.deepcopy(changed)
    structural["rooms"][0]["name"] = "Salón reformado"
    rejected = client.post(
        f"/api/v1/plans/{plan_id}/versions",
        json={"baseVersionId": child_version["id"], "plan": structural},
    )
    assert rejected.status_code == 409
    assert rejected.json()["code"] == "CONFLICT"

    no_change = client.post(
        f"/api/v1/plans/{plan_id}/versions",
        json={"baseVersionId": child_version["id"], "plan": changed},
    )
    assert no_change.status_code == 200
    assert no_change.json()["created"] is False
    assert no_change.json()["version"]["id"] == child_version["id"]


def test_limits_are_configurable(
    test_engine: Engine,
    migrated_database: str,
    sample_plan_data: dict[str, Any],
) -> None:
    settings = Settings(
        database_url=migrated_database,
        catalog_path=str(CATALOG),
        max_rooms_per_plan=7,
    )
    app = create_app(settings=settings, database_engine=test_engine)

    with TestClient(app) as client:
        project = create_project(client)
        response = client.post(
            f"/api/v1/projects/{project['id']}/plans/import",
            json=sample_plan_data,
        )

    assert response.status_code == 422
    assert response.json()["code"] == "SCOPE_EXCEEDED"
    assert response.json()["issues"][0]["path"] == "rooms"


def test_instance_dimensions_override_catalog_defaults(
    client: TestClient, sample_plan_data: dict[str, Any]
) -> None:
    project = create_project(client)
    data = copy.deepcopy(sample_plan_data)
    data["furniture"][0]["pose"]["widthMm"] = 2000
    imported = import_sample(client, project["id"], data)

    canonical = client.get(f"/api/v1/plan-versions/{imported['version']['id']}")
    sofa = next(item for item in canonical.json()["furniture"] if item["id"] == "f_sofa_living")
    catalog = client.get("/api/v1/furniture-catalog").json()
    catalog_item = next(item for item in catalog["items"] if item["code"] == "sofa_3p")

    assert sofa["pose"]["widthMm"] == 2000
    assert catalog_item["defaultWidthMm"] == 2200


def test_unknown_catalog_item_is_rejected(
    client: TestClient, sample_plan_data: dict[str, Any]
) -> None:
    project = create_project(client)
    data = copy.deepcopy(sample_plan_data)
    data["furniture"][0]["catalogId"] = "missing_item"

    response = client.post(f"/api/v1/projects/{project['id']}/plans/import", json=data)

    assert response.status_code == 422
    assert response.json()["code"] == "CATALOG_INVALID"


def test_invalid_payload_reports_field_path(
    client: TestClient, sample_plan_data: dict[str, Any]
) -> None:
    project = create_project(client)
    data = copy.deepcopy(sample_plan_data)
    data["furniture"][0]["pose"]["widthMm"] = 2200.5

    response = client.post(f"/api/v1/projects/{project['id']}/plans/import", json=data)

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    paths = [issue["path"] for issue in response.json()["issues"]]
    assert any("furniture" in path and "widthMm" in path for path in paths)


def test_versions_are_immutable_at_database_level(
    client: TestClient,
    test_engine: Engine,
    sample_plan_data: dict[str, Any],
) -> None:
    project = create_project(client)
    imported = import_sample(client, project["id"], sample_plan_data)
    version_id = imported["version"]["id"]

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text("UPDATE plan_versions SET content_hash = repeat('0', 64) WHERE id = :id"),
            {"id": version_id},
        )

    with pytest.raises(DBAPIError), test_engine.begin() as connection:
        connection.execute(
            text("DELETE FROM rooms WHERE plan_version_id = :id"),
            {"id": version_id},
        )


def test_project_listing_detail_and_not_found(client: TestClient) -> None:
    project = create_project(client, "Proyecto listado")

    listing = client.get("/api/v1/projects")
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()] == [project["id"]]

    detail = client.get(f"/api/v1/projects/{project['id']}")
    assert detail.status_code == 200
    assert detail.json()["project"]["name"] == "Proyecto listado"
    assert detail.json()["plans"] == []

    missing = client.get("/api/v1/projects/00000000-0000-7000-8000-000000000000")
    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"
