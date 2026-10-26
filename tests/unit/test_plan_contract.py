import copy
import json
from typing import Any

import pytest
from pydantic import ValidationError
from spacemind_domain.canonical import (
    canonical_json,
    content_hash,
    structure_hash,
)
from spacemind_domain.catalog import Catalog
from spacemind_domain.errors import CatalogError, ScopeExceededError
from spacemind_domain.plan import PlanDocument
from spacemind_domain.validation import PlanLimits, validate_plan


def test_sample_plan_is_valid(sample_plan: PlanDocument, catalog: Catalog) -> None:
    report = validate_plan(sample_plan, catalog, PlanLimits())

    assert report.valid is True
    assert report.rooms == 8
    assert report.furniture == 36
    assert len(report.content_hash) == 64


def test_plan_serialization_round_trip(sample_plan: PlanDocument) -> None:
    encoded = sample_plan.model_dump_json(by_alias=True)
    decoded = PlanDocument.model_validate_json(encoded)

    assert decoded == sample_plan
    assert decoded.metadata == sample_plan.metadata
    assert content_hash(decoded) == content_hash(sample_plan)


def test_hash_ignores_array_order(sample_plan: PlanDocument) -> None:
    reordered = sample_plan.model_copy(deep=True)
    reordered.rooms.reverse()
    reordered.walls.reverse()
    reordered.furniture.reverse()
    for wall in reordered.walls:
        wall.openings.reverse()

    assert content_hash(reordered) == content_hash(sample_plan)
    assert structure_hash(reordered) == structure_hash(sample_plan)
    assert canonical_json(reordered) == canonical_json(sample_plan)


def test_canonical_metadata_changes_content_hash_but_not_structure(
    sample_plan: PlanDocument,
) -> None:
    changed = sample_plan.model_copy(deep=True)
    assert changed.metadata is not None
    changed.metadata.notes = "Nota canónica distinta"

    assert content_hash(changed) != content_hash(sample_plan)
    assert structure_hash(changed) == structure_hash(sample_plan)
    assert json.loads(canonical_json(changed))["metadata"]["notes"] == ("Nota canónica distinta")


def test_furniture_change_keeps_structure(sample_plan: PlanDocument) -> None:
    changed = sample_plan.model_copy(deep=True)
    changed.furniture[0].pose.center_mm = [3100, 3400]

    assert structure_hash(changed) == structure_hash(sample_plan)
    assert content_hash(changed) != content_hash(sample_plan)


def test_float_measurements_are_rejected(sample_plan_data: dict[str, Any]) -> None:
    data = copy.deepcopy(sample_plan_data)
    data["furniture"][0]["pose"]["widthMm"] = 2200.5

    with pytest.raises(ValidationError):
        PlanDocument.model_validate(data)


def test_non_rectangular_room_is_rejected(sample_plan_data: dict[str, Any]) -> None:
    data = copy.deepcopy(sample_plan_data)
    data["rooms"][0]["polygonMm"][1] = [5500, 0]

    with pytest.raises(ValidationError):
        PlanDocument.model_validate(data)


def test_unknown_room_reference_is_rejected(
    sample_plan_data: dict[str, Any],
) -> None:
    data = copy.deepcopy(sample_plan_data)
    data["furniture"][0]["roomId"] = "room_missing"

    with pytest.raises(ValidationError):
        PlanDocument.model_validate(data)


def test_opening_outside_wall_is_rejected(
    sample_plan_data: dict[str, Any],
) -> None:
    data = copy.deepcopy(sample_plan_data)
    data["walls"][0]["openings"][0]["offsetMm"] = 12000

    with pytest.raises(ValidationError):
        PlanDocument.model_validate(data)


def test_negative_sill_is_rejected(sample_plan_data: dict[str, Any]) -> None:
    data = copy.deepcopy(sample_plan_data)
    data["walls"][0]["openings"][0]["sillMm"] = -1

    with pytest.raises(ValidationError):
        PlanDocument.model_validate(data)


def test_duplicate_ids_are_rejected(sample_plan_data: dict[str, Any]) -> None:
    data = copy.deepcopy(sample_plan_data)
    data["rooms"][1]["id"] = data["rooms"][0]["id"]

    with pytest.raises(ValidationError):
        PlanDocument.model_validate(data)


def test_furniture_height_is_checked_against_ceiling(
    sample_plan_data: dict[str, Any],
) -> None:
    data = copy.deepcopy(sample_plan_data)
    data["furniture"][0]["heightMm"] = 3000

    with pytest.raises(ValidationError):
        PlanDocument.model_validate(data)


def test_configurable_room_limit(sample_plan: PlanDocument, catalog: Catalog) -> None:
    with pytest.raises(ScopeExceededError):
        validate_plan(sample_plan, catalog, PlanLimits(max_rooms_per_plan=7))


def test_configurable_furniture_limit(sample_plan: PlanDocument, catalog: Catalog) -> None:
    with pytest.raises(ScopeExceededError):
        validate_plan(sample_plan, catalog, PlanLimits(max_furniture_per_plan=35))


def test_unknown_catalog_item_is_rejected(sample_plan: PlanDocument, catalog: Catalog) -> None:
    changed = sample_plan.model_copy(deep=True)
    changed.furniture[0].catalog_id = "missing_item"

    with pytest.raises(CatalogError):
        validate_plan(changed, catalog, PlanLimits())


def test_catalog_version_mismatch_is_rejected(sample_plan: PlanDocument, catalog: Catalog) -> None:
    changed = sample_plan.model_copy(deep=True)
    changed.catalog_version = "2099.01"

    with pytest.raises(CatalogError):
        validate_plan(changed, catalog, PlanLimits())


def test_unsupported_schema_version_is_rejected(
    sample_plan_data: dict[str, Any],
) -> None:
    data = copy.deepcopy(sample_plan_data)
    data["schemaVersion"] = "0.2.0"

    with pytest.raises(ValidationError):
        PlanDocument.model_validate(data)


def test_canonical_json_is_valid_json(sample_plan: PlanDocument) -> None:
    payload = json.loads(canonical_json(sample_plan))

    assert payload["schemaVersion"] == "0.1.0"
    assert len(payload["rooms"]) == 8
    assert len(payload["furniture"]) == 36


def test_default_limits_are_10_rooms_and_50_furniture() -> None:
    limits = PlanLimits()

    assert limits.max_rooms_per_plan == 10
    assert limits.max_furniture_per_plan == 50
