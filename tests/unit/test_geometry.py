from typing import Any

import pytest
from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import Furniture, PlanDocument
from pydantic import ValidationError
from shapely.geometry import box

from locoloco_geometry import (
    FixedObstacle,
    GeometryConfig,
    furniture_footprint,
    validate_plan_geometry,
)


def furniture(
    furniture_id: str = "f_table",
    center: tuple[int, int] = (3000, 1500),
    width: int = 1100,
    depth: int = 600,
    rotation: int = 0,
    locked: bool = False,
    height: int = 450,
    catalog_id: str = "coffee_table",
) -> dict[str, Any]:
    return {
        "id": furniture_id,
        "catalogId": catalog_id,
        "roomId": "room_test",
        "label": furniture_id,
        "pose": {
            "centerMm": [center[0], center[1]],
            "widthMm": width,
            "depthMm": depth,
            "rotationDeg": rotation,
        },
        "heightMm": height,
        "locked": locked,
    }


def plan_data(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "schemaVersion": "0.1.0",
        "catalogVersion": "2026.10",
        "units": "mm",
        "coordinateSystem": {
            "origin": "top-left",
            "xAxis": "right",
            "yAxis": "down",
            "rotation": "clockwise",
        },
        "id": "plan_geometry_test",
        "name": "Plano de geometría",
        "rooms": [
            {
                "id": "room_test",
                "name": "Salón",
                "type": "living_room",
                "polygonMm": [[0, 0], [6000, 0], [6000, 4000], [0, 4000]],
                "ceilingHeightMm": 2600,
            }
        ],
        "walls": [
            {
                "id": "wall_south",
                "startMm": [0, 4000],
                "endMm": [6000, 4000],
                "thicknessMm": 100,
                "heightMm": 2600,
                "openings": [
                    {
                        "id": "door_main",
                        "kind": "door",
                        "offsetMm": 2500,
                        "widthMm": 800,
                        "heightMm": 2100,
                        "roomId": "room_test",
                        "swing": {
                            "hinge": "start",
                            "side": "interior",
                            "angleDeg": 90,
                        },
                    }
                ],
            },
            {
                "id": "wall_north",
                "startMm": [0, 0],
                "endMm": [6000, 0],
                "thicknessMm": 100,
                "heightMm": 2600,
                "openings": [
                    {
                        "id": "window_main",
                        "kind": "window",
                        "offsetMm": 2000,
                        "widthMm": 1200,
                        "heightMm": 1200,
                        "sillMm": 900,
                        "roomId": "room_test",
                    }
                ],
            },
        ],
        "furniture": items,
    }


def valid_plan(items: list[dict[str, Any]] | None = None) -> PlanDocument:
    return PlanDocument.model_validate(plan_data(items or [furniture()]))


def test_valid_geometry(sample_plan: PlanDocument, catalog: Catalog) -> None:
    report = validate_plan_geometry(valid_plan(), catalog)

    assert report.valid is True
    assert report.hard_violations == []
    assert report.rooms["room_test"].door_count == 1
    assert report.rooms["room_test"].connected is True


def test_reference_plan_has_zero_hard_violations(
    reference_plan: PlanDocument, catalog: Catalog
) -> None:
    report = validate_plan_geometry(reference_plan, catalog)

    assert report.valid is True
    assert report.hard_violations == []
    assert len(report.rooms) == 7
    assert len(reference_plan.furniture) == 28


def test_furniture_outside_and_partially_outside(
    sample_plan: PlanDocument, catalog: Catalog
) -> None:
    outside = validate_plan_geometry(
        valid_plan([furniture(center=(7000, 1000))]),
        catalog,
    )
    partial = validate_plan_geometry(
        valid_plan([furniture(center=(6000, 1000))]),
        catalog,
    )

    assert outside.valid is False
    assert partial.valid is False
    assert any(v.code == "OUT_OF_ROOM" for v in outside.hard_violations)
    assert any(v.code == "OUT_OF_ROOM" for v in partial.hard_violations)


def test_containment_tolerance(sample_plan: PlanDocument, catalog: Catalog) -> None:
    exact = validate_plan_geometry(
        valid_plan([furniture(center=(5450, 1000))]),
        catalog,
    )
    within_tolerance = validate_plan_geometry(
        valid_plan([furniture(center=(5455, 1000))]),
        catalog,
    )
    outside_tolerance = validate_plan_geometry(
        valid_plan([furniture(center=(5461, 1000))]),
        catalog,
    )

    assert exact.valid is True
    assert within_tolerance.valid is True
    assert outside_tolerance.valid is False


def test_contact_and_overlap(sample_plan: PlanDocument, catalog: Catalog) -> None:
    contact = validate_plan_geometry(
        valid_plan(
            [
                furniture("f_left", center=(2000, 1000)),
                furniture("f_right", center=(3100, 1000)),
            ]
        ),
        catalog,
    )
    overlap = validate_plan_geometry(
        valid_plan(
            [
                furniture("f_left", center=(2000, 1000)),
                furniture("f_right", center=(2600, 1000)),
            ]
        ),
        catalog,
    )

    assert contact.valid is True
    assert overlap.valid is False
    assert any(v.code == "OVERLAP" for v in overlap.hard_violations)


def test_overlap_tolerance_is_configurable(sample_plan: PlanDocument, catalog: Catalog) -> None:
    plan = valid_plan(
        [
            furniture("f_left", center=(2000, 1000)),
            furniture("f_right", center=(2600, 1000)),
        ]
    )
    report = validate_plan_geometry(
        plan,
        catalog,
        config=GeometryConfig(overlap_tolerance_mm2=400_000),
    )

    assert report.valid is True


def test_footprint_rotations() -> None:
    source = Furniture.model_validate(
        {
            "id": "f_rotate",
            "catalogId": "coffee_table",
            "roomId": "room_test",
            "label": "Mesa",
            "pose": {
                "centerMm": [3000, 2000],
                "widthMm": 1100,
                "depthMm": 600,
                "rotationDeg": 0,
            },
            "heightMm": 450,
        }
    )

    expected = {
        0: (1100, 600),
        90: (600, 1100),
        180: (1100, 600),
        270: (600, 1100),
    }
    for rotation, (width, depth) in expected.items():
        rotated = source.model_copy(deep=True)
        rotated.pose.rotation_deg = rotation
        bounds = furniture_footprint(rotated).bounds
        assert round(bounds[2] - bounds[0]) == width
        assert round(bounds[3] - bounds[1]) == depth


def test_invalid_rotation_and_config_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Furniture.model_validate(
            {
                "id": "f_bad",
                "catalogId": "coffee_table",
                "roomId": "room_test",
                "label": "Mesa",
                "pose": {
                    "centerMm": [3000, 2000],
                    "widthMm": 1100,
                    "depthMm": 600,
                    "rotationDeg": 45,
                },
                "heightMm": 450,
            }
        )

    with pytest.raises(ValidationError):
        GeometryConfig(grid_resolution_mm=0)


def test_door_blocked_by_furniture_and_obstacle(
    sample_plan: PlanDocument, catalog: Catalog
) -> None:
    furniture_block = validate_plan_geometry(
        valid_plan([furniture(center=(2900, 3600))]),
        catalog,
    )
    obstacle_block = validate_plan_geometry(
        valid_plan(),
        catalog,
        obstacles=[FixedObstacle("door_obstacle", box(2500, 3300, 3500, 4000))],
    )

    assert any(v.code == "DOOR_BLOCKED" for v in furniture_block.hard_violations)
    assert any(v.code == "DOOR_BLOCKED" for v in obstacle_block.hard_violations)


def test_fixed_obstacle_collision_is_hard(sample_plan: PlanDocument, catalog: Catalog) -> None:
    report = validate_plan_geometry(
        valid_plan(),
        catalog,
        obstacles=[FixedObstacle("column", box(2400, 1200, 2600, 1400))],
    )

    assert report.valid is False
    assert any(v.code == "OBSTACLE_COLLISION" for v in report.hard_violations)


def test_fixed_obstacle_in_use_space_is_hard(sample_plan: PlanDocument, catalog: Catalog) -> None:
    report = validate_plan_geometry(
        valid_plan([furniture("f_table", center=(3000, 1500))]),
        catalog,
        obstacles=[FixedObstacle("use_space_column", box(2200, 1850, 3800, 1900))],
    )

    assert report.valid is False
    assert any(v.code == "USE_SPACE_BLOCKED" for v in report.hard_violations)


def test_compatible_companions_can_share_use_space(
    sample_plan: PlanDocument, catalog: Catalog
) -> None:
    report = validate_plan_geometry(
        valid_plan(
            [
                furniture(
                    "f_table",
                    center=(3000, 1500),
                    width=1600,
                    depth=900,
                    height=750,
                    catalog_id="dining_table",
                ),
                furniture(
                    "f_chair",
                    center=(3000, 2300),
                    width=450,
                    depth=450,
                    height=900,
                    catalog_id="dining_chair",
                ),
            ]
        ),
        catalog,
    )

    assert report.valid is True
    assert report.hard_violations == []


def test_clearance_blocked_is_hard(sample_plan: PlanDocument, catalog: Catalog) -> None:
    report = validate_plan_geometry(
        valid_plan(
            [
                furniture("f_left", center=(2000, 1000)),
                furniture(
                    "f_right",
                    center=(3200, 1000),
                    width=900,
                    depth=350,
                    height=2000,
                    catalog_id="bookshelf",
                ),
            ]
        ),
        catalog,
    )

    assert report.valid is False
    assert any(v.code in {"USE_SPACE_BLOCKED", "USE_SPACE_OVERLAP"} for v in report.hard_violations)


def test_window_access_is_hard(sample_plan: PlanDocument, catalog: Catalog) -> None:
    tall = furniture(
        "f_bookshelf",
        center=(2800, 200),
        width=900,
        depth=350,
        height=2000,
        catalog_id="bookshelf",
    )
    report = validate_plan_geometry(valid_plan([tall]), catalog)

    assert report.valid is False
    assert any(v.code == "WINDOW_BLOCKED" for v in report.hard_violations)


def test_blocked_circulation_and_narrow_aisle(sample_plan: PlanDocument, catalog: Catalog) -> None:
    blocked = validate_plan_geometry(
        valid_plan(),
        catalog,
        obstacles=[FixedObstacle("barrier", box(0, 2200, 6000, 2600))],
    )
    narrow = validate_plan_geometry(
        valid_plan(),
        catalog,
        obstacles=[
            FixedObstacle("left", box(0, 2200, 2800, 2600)),
            FixedObstacle("right", box(3200, 2200, 6000, 2600)),
        ],
    )

    relaxed = validate_plan_geometry(
        valid_plan(),
        catalog,
        obstacles=[
            FixedObstacle("left", box(0, 2200, 2800, 2600)),
            FixedObstacle("right", box(3200, 2200, 6000, 2600)),
        ],
        config=GeometryConfig(min_aisle_mm=300),
    )

    assert blocked.valid is False
    assert any(v.rule_id == "R-GEOM-13" for v in blocked.hard_violations)
    assert narrow.valid is False
    assert any(v.code == "AISLE_TOO_NARROW" for v in narrow.hard_violations)
    assert relaxed.valid is True


def test_locked_furniture_must_keep_original_pose(
    sample_plan: PlanDocument, catalog: Catalog
) -> None:
    base = valid_plan([furniture(locked=True, center=(3000, 1000))])
    moved = valid_plan([furniture(locked=False, center=(3100, 1000))])
    report = validate_plan_geometry(moved, catalog, previous_plan=base)

    assert report.valid is False
    assert any(v.code == "LOCKED_MOVED" for v in report.hard_violations)


def test_sample_plan_regression_is_deterministic(
    sample_plan: PlanDocument, catalog: Catalog
) -> None:
    first = validate_plan_geometry(sample_plan, catalog)
    second = validate_plan_geometry(sample_plan, catalog)

    assert first == second
    assert len(first.rooms) == 8
    assert first.hard_violations
    assert any(v.rule_id == "R-GEOM-05" for v in first.hard_violations)
    assert any(v.rule_id == "R-GEOM-02" for v in first.hard_violations)
