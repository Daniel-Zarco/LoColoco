"""Read-only audit harness for the M2.1 redistribution engine.

The script never writes to PostgreSQL and never imports production services.
It loads the canonical catalog and the two example homes, runs the public
solver API in-process, and adds independent geometric checks plus small
synthetic cases under docs/evidence/m2-optimization/cases/.

Usage:
    .venv/Scripts/python.exe scripts/m2_audit.py
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument
from locoloco_domain.validation import PlanLimits, validate_plan
from locoloco_geometry.models import GeometryConfig
from locoloco_geometry.shapes import (
    clearance_zones,
    effective_clearance,
    furniture_footprint,
    room_polygon,
    window_access_zone,
)
from locoloco_geometry.validator import validate_plan_geometry
from shapely.geometry import Polygon

from locoloco_solver import (
    CandidateLimits,
    CandidateOptions,
    SolverOptions,
    generate_candidates,
    solve_redistribution,
)

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence" / "m2-optimization"
CASES = EVIDENCE / "cases"
CATALOG_PATH = ROOT / "data" / "catalog" / "furniture-catalog.json"
EXAMPLE_DIR = ROOT / "data" / "examples"
GEOMETRY = GeometryConfig()
TOLERANCE = GEOMETRY.overlap_tolerance_mm2


# ---------------------------------------------------------------------------
# Canonical data helpers
# ---------------------------------------------------------------------------


def load_catalog() -> Catalog:
    return Catalog.model_validate_json(CATALOG_PATH.read_text(encoding="utf-8"))


def load_plan(name: str) -> PlanDocument:
    return PlanDocument.model_validate_json(
        (EXAMPLE_DIR / f"{name}.json").read_text(encoding="utf-8")
    )


def plan_dict(
    plan_id: str,
    name: str,
    rooms: list[dict[str, Any]],
    walls: list[dict[str, Any]],
    furniture: list[dict[str, Any]],
) -> dict[str, Any]:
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
        "id": plan_id,
        "name": name,
        "rooms": rooms,
        "walls": walls,
        "furniture": furniture,
    }


def room(
    room_id: str,
    name: str,
    kind: str,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    ceiling: int = 2600,
) -> dict[str, Any]:
    return {
        "id": room_id,
        "name": name,
        "type": kind,
        "polygonMm": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
        "ceilingHeightMm": ceiling,
    }


def wall(
    wall_id: str,
    start: tuple[int, int],
    end: tuple[int, int],
    openings: list[dict[str, Any]] | None = None,
    thickness: int = 100,
) -> dict[str, Any]:
    return {
        "id": wall_id,
        "startMm": list(start),
        "endMm": list(end),
        "thicknessMm": thickness,
        "heightMm": 2600,
        "openings": openings or [],
    }


def opening(
    opening_id: str,
    kind: str,
    offset: int,
    width: int,
    room_id: str,
    height: int = 2100,
    sill: int | None = None,
    swing: bool = True,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": opening_id,
        "kind": kind,
        "offsetMm": offset,
        "widthMm": width,
        "heightMm": height,
        "roomId": room_id,
    }
    if sill is not None:
        payload["sillMm"] = sill
    if swing and kind == "door":
        payload["swing"] = {"hinge": "start", "side": "interior", "angleDeg": 90}
    return payload


def furniture(
    item_id: str,
    catalog_id: str,
    room_id: str,
    center: tuple[int, int],
    rotation: int = 0,
    width: int | None = None,
    depth: int | None = None,
    height: int | None = None,
    locked: bool = False,
    clearance: dict[str, int] | None = None,
) -> dict[str, Any]:
    defaults = {
        "bed_160": (1600, 2000, 600),
        "bed_135": (1350, 1900, 600),
        "wardrobe_1p": (1000, 600, 2200),
        "wardrobe_2p": (1800, 600, 2200),
        "dresser_120": (1200, 500, 800),
        "nightstand_45": (450, 400, 550),
        "chair": (450, 450, 900),
        "dining_chair": (450, 450, 900),
        "sofa_3p": (2200, 900, 850),
        "bookshelf": (900, 350, 2000),
        "coffee_table": (1100, 600, 450),
        "dining_table": (1600, 900, 750),
        "tv_stand": (1600, 400, 500),
    }
    default_width, default_depth, default_height = defaults[catalog_id]
    payload: dict[str, Any] = {
        "id": item_id,
        "catalogId": catalog_id,
        "roomId": room_id,
        "label": item_id,
        "pose": {
            "centerMm": [center[0], center[1]],
            "widthMm": width or default_width,
            "depthMm": depth or default_depth,
            "rotationDeg": rotation,
        },
        "heightMm": height or default_height,
        "locked": locked,
    }
    if clearance is not None:
        payload["clearanceMm"] = clearance
    return payload


def synthetic_cases() -> dict[str, dict[str, Any]]:
    cases: dict[str, dict[str, Any]] = {}

    cases["door_shared_one_side"] = plan_dict(
        "plan_case_door_shared",
        "Caso: puerta compartida protegida solo en un lado",
        [
            room("room_a", "Salón", "living_room", 0, 0, 4000, 3000),
            room("room_b", "Dormitorio", "bedroom", 4000, 0, 8000, 3000),
        ],
        [
            wall(
                "wall_shared",
                (4000, 0),
                (4000, 3000),
                [opening("door_shared", "door", 1000, 900, "room_a")],
            ),
            wall(
                "wall_b_south",
                (4000, 3000),
                (8000, 3000),
                [opening("door_b", "door", 1000, 900, "room_b")],
                thickness=200,
            ),
        ],
        [
            furniture("f_chair_a", "chair", "room_a", (1000, 1000)),
            furniture(
                "f_wardrobe_b",
                "wardrobe_1p",
                "room_b",
                (4300, 1450),
                rotation=90,
            ),
        ],
    )

    cases["door_width_1600"] = plan_dict(
        "plan_case_door_width",
        "Caso: puerta ancha y zona de acceso de 800 mm",
        [room("room_test", "Salón", "living_room", 0, 0, 6000, 4000)],
        [
            wall(
                "wall_south",
                (0, 4000),
                (6000, 4000),
                [opening("door_wide", "door", 2200, 1600, "room_test")],
                thickness=200,
            )
        ],
        [furniture("f_chair", "chair", "room_test", (2300, 3600))],
    )

    cases["passage_only"] = plan_dict(
        "plan_case_passage_only",
        "Caso: habitación solo con passage",
        [room("room_test", "Salón", "living_room", 0, 0, 6000, 4000)],
        [
            wall(
                "wall_south",
                (0, 4000),
                (6000, 4000),
                [opening("passage", "passage", 2000, 2000, "room_test", height=2400)],
                thickness=200,
            )
        ],
        [furniture("f_chair", "chair", "room_test", (1000, 1000))],
    )

    cases["passage_blocked_with_door"] = plan_dict(
        "plan_case_passage_blocked",
        "Caso: passage bloqueado con otra puerta disponible",
        [room("room_test", "Salón", "living_room", 0, 0, 6000, 4000)],
        [
            wall(
                "wall_south",
                (0, 4000),
                (6000, 4000),
                [opening("passage", "passage", 2000, 2000, "room_test", height=2400)],
                thickness=200,
            ),
            wall(
                "wall_north",
                (0, 0),
                (6000, 0),
                [opening("door_north", "door", 2500, 900, "room_test")],
                thickness=200,
            ),
        ],
        [furniture("f_sofa", "sofa_3p", "room_test", (3000, 3500), rotation=0)],
    )

    cases["window_tall"] = plan_dict(
        "plan_case_window_tall",
        "Caso: mueble alto bloqueando ventana",
        [room("room_test", "Salón", "living_room", 0, 0, 4000, 3000)],
        [
            wall(
                "wall_north",
                (0, 0),
                (4000, 0),
                [opening("window", "window", 1000, 2000, "room_test", height=1400, sill=900)],
                thickness=200,
            ),
            wall(
                "wall_south",
                (0, 3000),
                (4000, 3000),
                [opening("door", "door", 1500, 900, "room_test")],
                thickness=200,
            ),
        ],
        [furniture("f_bookshelf", "bookshelf", "room_test", (2000, 175))],
    )

    cases["clearance_overlap"] = plan_dict(
        "plan_case_clearance_overlap",
        "Caso: clearance de dos sillas solapado sin solape de huellas",
        [room("room_test", "Salón", "living_room", 0, 0, 4000, 3000)],
        [
            wall(
                "wall_south",
                (0, 3000),
                (4000, 3000),
                [opening("door", "door", 1500, 900, "room_test")],
                thickness=200,
            )
        ],
        [
            furniture("f_chair_1", "chair", "room_test", (1000, 1000)),
            furniture("f_chair_2", "chair", "room_test", (1000, 1800), rotation=180),
        ],
    )

    cases["orientation_back_to_wall"] = plan_dict(
        "plan_case_orientation",
        "Caso: cama con el frente contra la pared",
        [room("room_test", "Dormitorio", "bedroom", 0, 0, 4000, 3000)],
        [
            wall(
                "wall_south",
                (0, 3000),
                (4000, 3000),
                [opening("door", "door", 1500, 900, "room_test")],
                thickness=200,
            )
        ],
        [furniture("f_bed", "bed_160", "room_test", (2000, 1000), rotation=180)],
    )

    cases["empty_scope"] = plan_dict(
        "plan_case_empty_scope",
        "Caso: habitación sin muebles móviles",
        [room("room_test", "Dormitorio", "bedroom", 0, 0, 4000, 3000)],
        [
            wall(
                "wall_south",
                (0, 3000),
                (4000, 3000),
                [opening("door", "door", 1500, 900, "room_test")],
                thickness=200,
            )
        ],
        [furniture("f_wardrobe", "wardrobe_1p", "room_test", (1000, 500), locked=True)],
    )

    cases["preserve_room_function"] = plan_dict(
        "plan_case_preserve",
        "Caso: sofá en dormitorio con preserveRoomFunction=false",
        [room("room_test", "Dormitorio", "bedroom", 0, 0, 5000, 4000)],
        [
            wall(
                "wall_south",
                (0, 4000),
                (5000, 4000),
                [opening("door", "door", 2000, 900, "room_test")],
                thickness=200,
            )
        ],
        [furniture("f_sofa", "sofa_3p", "room_test", (2500, 1500))],
    )

    cases["pruning_false_infeasible"] = plan_dict(
        "plan_case_pruning",
        "Caso: poda que elimina la única combinación compatible",
        [room("room_test", "Salón", "living_room", 0, 0, 6000, 4000)],
        [
            wall(
                "wall_south",
                (0, 4000),
                (6000, 4000),
                [opening("door", "door", 2500, 900, "room_test")],
                thickness=200,
            )
        ],
        [
            furniture("f_sofa_a", "sofa_3p", "room_test", (1500, 1000)),
            furniture("f_sofa_b", "sofa_3p", "room_test", (4500, 1000)),
        ],
    )

    cases["irregular_l_shape"] = plan_dict(
        "plan_case_irregular",
        "Caso: habitación en L",
        [
            {
                "id": "room_test",
                "name": "Salón en L",
                "type": "living_room",
                "polygonMm": [
                    [0, 0],
                    [6000, 0],
                    [6000, 3000],
                    [3000, 3000],
                    [3000, 4000],
                    [0, 4000],
                ],
                "ceilingHeightMm": 2600,
            }
        ],
        [
            wall(
                "wall_south",
                (0, 4000),
                (3000, 4000),
                [opening("door", "door", 1000, 900, "room_test")],
                thickness=200,
            )
        ],
        [furniture("f_chair", "chair", "room_test", (1000, 1000))],
    )

    cases["invalid_geometry_import"] = plan_dict(
        "plan_case_invalid_geometry",
        "Caso: geometría inválida aceptada por validate_plan",
        [room("room_test", "Salón", "living_room", 0, 0, 4000, 3000)],
        [
            wall(
                "wall_south",
                (0, 3000),
                (4000, 3000),
                [opening("door", "door", 1500, 900, "room_test")],
                thickness=200,
            )
        ],
        [furniture("f_chair", "chair", "room_test", (5000, 1500))],
    )

    return cases


def big_scope_plan() -> PlanDocument:
    rooms = [
        room("room_big", "Sala grande", "living_room", 0, 0, 12000, 12000),
    ]
    walls = [
        wall(
            "wall_south",
            (0, 12000),
            (12000, 12000),
            [opening("door", "door", 5500, 900, "room_big")],
        )
    ]
    furniture_items = []
    for index in range(50):
        x = 500 + (index % 10) * 1100
        y = 500 + (index // 10) * 2200
        furniture_items.append(furniture(f"f_{index}", "chair", "room_big", (x, y)))
    return PlanDocument.model_validate(
        plan_dict("plan_big_scope", "Cincuenta sillas", rooms, walls, furniture_items)
    )


# ---------------------------------------------------------------------------
# Independent geometry checks
# ---------------------------------------------------------------------------


def _wall_basis(wall: dict[str, Any]) -> tuple[tuple[float, float], tuple[float, float]]:
    dx = wall["endMm"][0] - wall["startMm"][0]
    dy = wall["endMm"][1] - wall["startMm"][1]
    length = math.hypot(dx, dy)
    return (dx / length, dy / length), (-dy / length, dx / length)


def _opening_zone_both_sides(
    wall: dict[str, Any],
    opening: dict[str, Any],
    depth: float,
) -> list[tuple[str, Polygon]]:
    unit, normal = _wall_basis(wall)
    distance = opening["offsetMm"] + opening["widthMm"] / 2
    boundary = (
        wall["startMm"][0] + unit[0] * distance,
        wall["startMm"][1] + unit[1] * distance,
    )
    half_width = opening["widthMm"] / 2
    zones: list[tuple[str, Polygon]] = []
    for sign, label in ((1.0, "positive"), (-1.0, "negative")):
        nx, ny = normal[0] * sign, normal[1] * sign
        start = (
            boundary[0] + nx * (wall["thicknessMm"] / 2),
            boundary[1] + ny * (wall["thicknessMm"] / 2),
        )
        end = (
            boundary[0] + nx * (wall["thicknessMm"] / 2 + depth),
            boundary[1] + ny * (wall["thicknessMm"] / 2 + depth),
        )
        zones.append(
            (
                label,
                Polygon(
                    [
                        (start[0] - unit[0] * half_width, start[1] - unit[1] * half_width),
                        (start[0] + unit[0] * half_width, start[1] + unit[1] * half_width),
                        (end[0] + unit[0] * half_width, end[1] + unit[1] * half_width),
                        (end[0] - unit[0] * half_width, end[1] - unit[1] * half_width),
                    ]
                ),
            )
        )
    return zones


def independent_checks(
    plan: PlanDocument,
    proposed: PlanDocument,
    selected_rooms: list[str],
    catalog: Catalog,
) -> dict[str, Any]:
    catalog_by_code = {item.code: item for item in catalog.items}
    rooms = {entry.id: entry for entry in plan.rooms}
    polygons = {entry.id: room_polygon(entry) for entry in plan.rooms}
    {item.id: item for item in proposed.furniture}
    original_by_id = {item.id: item for item in plan.furniture}
    selected = set(selected_rooms)

    overlaps: list[dict[str, Any]] = []
    outside: list[dict[str, Any]] = []
    locked_changes: list[str] = []
    clearance_hits: list[dict[str, Any]] = []
    clearance_use_hits: list[dict[str, Any]] = []
    window_hits: list[dict[str, Any]] = []
    door_hits: list[dict[str, Any]] = []
    passage_hits: list[dict[str, Any]] = []
    orientation_hits: list[dict[str, Any]] = []

    for item in proposed.furniture:
        footprint = furniture_footprint(item)
        room = rooms[item.room_id]
        if not polygons[item.room_id].buffer(GEOMETRY.wall_tolerance_mm).covers(footprint):
            outside.append({"furniture_id": item.id, "room_id": item.room_id})
        original = original_by_id.get(item.id)
        if (
            original is not None
            and original.locked
            and (
                item.room_id != original.room_id
                or item.pose != original.pose
                or item.height_mm != original.height_mm
            )
        ):
            locked_changes.append(item.id)
        catalog_item = catalog_by_code.get(item.catalog_id)
        if catalog_item is None:
            continue
        if room.type not in catalog_item.room_types:
            outside.append(
                {
                    "furniture_id": item.id,
                    "room_id": item.room_id,
                    "code": "ROOM_TYPE_INCOMPATIBLE",
                }
            )
        clearance = effective_clearance(item, catalog_item)
        for direction, zone in clearance_zones(item, clearance).items():
            for other in proposed.furniture:
                if other.id == item.id or other.room_id != item.room_id:
                    continue
                area = zone.intersection(furniture_footprint(other)).area
                if area > TOLERANCE:
                    clearance_hits.append(
                        {
                            "furniture_id": item.id,
                            "other_id": other.id,
                            "direction": direction,
                            "room_id": item.room_id,
                            "selected": item.room_id in selected,
                            "area_mm2": round(area, 1),
                        }
                    )
        if catalog_item.wall_affinity == "back":
            front = clearance_zones(item, clearance).get("front")
            if front is not None:
                outside_area = front.difference(polygons[item.room_id]).area
                if outside_area > TOLERANCE:
                    orientation_hits.append(
                        {
                            "furniture_id": item.id,
                            "room_id": item.room_id,
                            "selected": item.room_id in selected,
                            "front_outside_mm2": round(outside_area, 1),
                        }
                    )

    for first_index, first in enumerate(proposed.furniture):
        for second in proposed.furniture[first_index + 1 :]:
            if first.room_id != second.room_id:
                continue
            area = furniture_footprint(first).intersection(furniture_footprint(second)).area
            if area > TOLERANCE:
                overlaps.append(
                    {
                        "first": first.id,
                        "second": second.id,
                        "room_id": first.room_id,
                        "area_mm2": round(area, 1),
                    }
                )
            first_catalog = catalog_by_code.get(first.catalog_id)
            second_catalog = catalog_by_code.get(second.catalog_id)
            if first_catalog is None or second_catalog is None:
                continue
            first_zones = clearance_zones(first, effective_clearance(first, first_catalog))
            second_zones = clearance_zones(second, effective_clearance(second, second_catalog))
            for first_direction, first_zone in first_zones.items():
                for second_direction, second_zone in second_zones.items():
                    use_area = first_zone.intersection(second_zone).area
                    if use_area > TOLERANCE:
                        clearance_use_hits.append(
                            {
                                "first": first.id,
                                "second": second.id,
                                "first_direction": first_direction,
                                "second_direction": second_direction,
                                "room_id": first.room_id,
                                "selected": first.room_id in selected,
                                "area_mm2": round(use_area, 1),
                            }
                        )

    for wall_entry in plan.walls:
        raw_wall = wall_entry.model_dump(by_alias=True, mode="json")
        for raw_opening in wall_entry.openings:
            raw = raw_opening.model_dump(by_alias=True, mode="json")
            if raw_opening.kind == "window":
                if raw_opening.sill_mm is None or raw_opening.room_id not in rooms:
                    continue
                zone = window_access_zone(
                    wall_entry,
                    raw_opening,
                    rooms[raw_opening.room_id],
                    GEOMETRY,
                )
                if zone is None:
                    continue
                clipped = zone.intersection(polygons[raw_opening.room_id])
                for item in proposed.furniture:
                    if item.room_id != raw_opening.room_id or item.height_mm <= raw_opening.sill_mm:
                        continue
                    area = furniture_footprint(item).intersection(clipped).area
                    if area > TOLERANCE:
                        window_hits.append(
                            {
                                "opening_id": raw_opening.id,
                                "furniture_id": item.id,
                                "room_id": item.room_id,
                                "selected": item.room_id in selected,
                                "area_mm2": round(area, 1),
                            }
                        )
                continue
            if raw_opening.kind not in {"door", "passage"}:
                continue
            depth = (
                GEOMETRY.door_clearance_mm if raw_opening.kind == "door" else GEOMETRY.min_aisle_mm
            )
            for side, zone in _opening_zone_both_sides(raw_wall, raw, depth):
                for room_entry in plan.rooms:
                    clipped = zone.intersection(polygons[room_entry.id])
                    if clipped.area <= TOLERANCE:
                        continue
                    for item in proposed.furniture:
                        if item.room_id != room_entry.id:
                            continue
                        area = furniture_footprint(item).intersection(clipped).area
                        if area > TOLERANCE:
                            target = door_hits if raw_opening.kind == "door" else passage_hits
                            target.append(
                                {
                                    "opening_id": raw_opening.id,
                                    "room_id": room_entry.id,
                                    "furniture_id": item.id,
                                    "side": side,
                                    "selected": room_entry.id in selected,
                                    "area_mm2": round(area, 1),
                                }
                            )

    # Grouping / use-distance diagnostics: nearest companion.
    grouping = {
        "dining_chair_to_table_mm": [],
        "nightstand_to_bed_mm": [],
        "coffee_table_to_sofa_mm": [],
    }
    by_room: dict[str, list[Any]] = defaultdict(list)
    for item in proposed.furniture:
        by_room[item.room_id].append(item)
    for items in by_room.values():
        tables = [item for item in items if item.catalog_id in {"dining_table"}]
        chairs = [item for item in items if item.catalog_id in {"dining_chair", "chair"}]
        for chair in chairs:
            if tables:
                grouping["dining_chair_to_table_mm"].append(
                    round(
                        min(
                            furniture_footprint(chair).distance(furniture_footprint(table))
                            for table in tables
                        ),
                        1,
                    )
                )
        beds = [item for item in items if item.catalog_id in {"bed_160", "bed_135", "bed_90"}]
        nightstands = [item for item in items if item.catalog_id == "nightstand_45"]
        for nightstand in nightstands:
            if beds:
                grouping["nightstand_to_bed_mm"].append(
                    round(
                        min(
                            furniture_footprint(nightstand).distance(furniture_footprint(bed))
                            for bed in beds
                        ),
                        1,
                    )
                )
        sofas = [item for item in items if item.catalog_id == "sofa_3p"]
        coffee_tables = [item for item in items if item.catalog_id == "coffee_table"]
        for coffee in coffee_tables:
            if sofas:
                grouping["coffee_table_to_sofa_mm"].append(
                    round(
                        min(
                            furniture_footprint(coffee).distance(furniture_footprint(sofa))
                            for sofa in sofas
                        ),
                        1,
                    )
                )

    return {
        "selected_rooms": sorted(selected),
        "footprint_overlaps": overlaps,
        "outside_or_incompatible": outside,
        "locked_changes": locked_changes,
        "clearance_overlaps": clearance_hits,
        "clearance_overlap_count": len(clearance_hits),
        "clearance_overlap_count_selected": sum(1 for hit in clearance_hits if hit["selected"]),
        "clearance_use_conflicts": clearance_use_hits,
        "clearance_use_conflict_count": len(clearance_use_hits),
        "clearance_use_conflict_count_selected": sum(
            1 for hit in clearance_use_hits if hit["selected"]
        ),
        "window_blocks": window_hits,
        "window_block_count_selected": sum(1 for hit in window_hits if hit["selected"]),
        "door_blocks_both_sides_full_width": door_hits,
        "door_block_count_selected": sum(1 for hit in door_hits if hit["selected"]),
        "passage_blocks_full_width": passage_hits,
        "passage_block_count_selected": sum(1 for hit in passage_hits if hit["selected"]),
        "front_outside_room": orientation_hits,
        "front_outside_selected": sum(1 for hit in orientation_hits if hit["selected"]),
        "grouping_distances_mm": grouping,
    }


# ---------------------------------------------------------------------------
# Solver runs
# ---------------------------------------------------------------------------


def options_for(
    room_ids: list[str],
    mode: str = "redistribute",
    alternatives: int = 3,
    time_limit: float = 90.0,
    min_diversity: int = 300,
    max_per_item: int = 80,
    max_total: int = 4000,
    rotations: list[int] | None = None,
    preserve_room_function: bool = True,
) -> SolverOptions:
    return SolverOptions(
        candidates=CandidateOptions(
            room_ids=room_ids,
            mode=mode,  # type: ignore[arg-type]
            rotations=rotations or [0, 90, 180, 270],  # type: ignore[arg-type]
            preserve_room_function=preserve_room_function,
            geometry_config=GEOMETRY,
            limits=CandidateLimits(
                max_candidates_per_item=max_per_item,
                max_total_candidates=max_total,
            ),
        ),
        alternatives=alternatives,
        min_diversity_mm=min_diversity,
        time_limit_seconds=time_limit,
        random_seed=42,
    )


def run_case(
    plan: PlanDocument,
    catalog: Catalog,
    options: SolverOptions,
) -> dict[str, Any]:
    started = time.perf_counter()
    candidates = generate_candidates(plan, catalog, options.candidates)
    generation_seconds = time.perf_counter() - started
    started = time.perf_counter()
    result = solve_redistribution(plan, catalog, options)
    solve_seconds = time.perf_counter() - started
    item_ids = [
        item.id
        for item in plan.furniture
        if not item.locked and item.room_id in options.candidates.room_ids
    ]
    reports = []
    for alternative in result.alternatives:
        move_types = Counter(move.move_type for move in alternative.moves)
        reports.append(
            {
                "id": alternative.id,
                "move_types": dict(move_types),
                "no_op": not any(move.move_type != "stay" for move in alternative.moves),
                "swap_complete": (
                    None
                    if options.candidates.mode != "swap"
                    else all(
                        move.move_type == "swap"
                        for move in alternative.moves
                        if move.furniture_id in item_ids
                    )
                ),
                "score": alternative.score.total,
                "score_breakdown": {
                    "circulation": alternative.score.circulation,
                    "free_space": alternative.score.free_space,
                    "functionality": alternative.score.functionality,
                    "visual_balance": alternative.score.visual_balance,
                },
                "soft_violation_codes": alternative.score.soft_violation_codes,
                "diversity_from_previous_mm": alternative.diversity_from_previous_mm,
                "moves": [
                    {
                        "furniture_id": move.furniture_id,
                        "move_type": move.move_type,
                        "from_room_id": move.from_room_id,
                        "to_room_id": move.to_room_id,
                    }
                    for move in alternative.moves
                ],
                "independent": independent_checks(
                    plan,
                    alternative.plan,
                    list(options.candidates.room_ids),
                    catalog,
                ),
            }
        )
    pairwise_distances: list[float] = []
    for index, first in enumerate(result.alternatives):
        for second in result.alternatives[:index]:
            first_by_id = {item.id: item for item in first.plan.furniture}
            second_by_id = {item.id: item for item in second.plan.furniture}
            if item_ids:
                pairwise_distances.append(
                    round(
                        sum(
                            math.hypot(
                                first_by_id[item_id].pose.center_mm[0]
                                - second_by_id[item_id].pose.center_mm[0],
                                first_by_id[item_id].pose.center_mm[1]
                                - second_by_id[item_id].pose.center_mm[1],
                            )
                            for item_id in item_ids
                        )
                        / len(item_ids),
                        3,
                    )
                )
    return {
        "mode": options.candidates.mode,
        "room_ids": list(options.candidates.room_ids),
        "pairwise_diversity_mm": sorted(pairwise_distances),
        "baseline_independent": independent_checks(
            plan,
            plan,
            list(options.candidates.room_ids),
            catalog,
        ),
        "candidate_generation_seconds": round(generation_seconds, 3),
        "solve_seconds": round(solve_seconds, 3),
        "total_seconds": round(generation_seconds + solve_seconds, 3),
        "status": result.status,
        "reason": result.reason,
        "alternatives": reports,
        "diagnostics": [
            {
                "code": diagnostic.code,
                "severity": diagnostic.severity,
                "message": diagnostic.message,
                "furniture_id": diagnostic.furniture_id,
                "room_id": diagnostic.room_id,
            }
            for diagnostic in result.diagnostics
        ],
        "stats": result.stats.model_dump(by_alias=True),
        "candidate_stats": candidates.stats.model_dump(by_alias=True),
        "rejection_counts": dict(candidates.rejection_counts),
        "quality_counts": dict(candidates.quality_counts),
        "ready_for_solver": candidates.ready_for_solver,
        "graph_complete": candidates.graph_complete,
    }


def run_home(plan: PlanDocument, catalog: Catalog) -> dict[str, Any]:
    {entry.id: entry for entry in plan.rooms}
    results: dict[str, Any] = {
        "plan_id": plan.id,
        "name": plan.name,
        "rooms": {},
        "swaps": {},
        "baseline_validation": {
            "valid": validate_plan_geometry(plan, catalog).valid,
            "hard": [
                violation.code
                for violation in validate_plan_geometry(plan, catalog).hard_violations
            ],
            "quality": [
                violation.code
                for violation in validate_plan_geometry(plan, catalog).quality_violations
            ],
        },
    }
    for room_entry in plan.rooms:
        results["rooms"][room_entry.id] = run_case(
            plan,
            catalog,
            options_for([room_entry.id]),
        )
    bedroom_ids = [entry.id for entry in plan.rooms if entry.type == "bedroom"]
    if len(bedroom_ids) >= 2:
        for first, second in [(bedroom_ids[0], bedroom_ids[1])]:
            results["swaps"][f"{first}__{second}"] = run_case(
                plan,
                catalog,
                options_for([first, second], mode="swap"),
            )
    return results


def performance_probes(catalog: Catalog) -> dict[str, Any]:
    modern = load_plan("casa_moderna_3_dormitorios")
    normal_options = options_for(
        ["room_living"],
        alternatives=3,
        time_limit=1,
    )
    started = time.perf_counter()
    normal = solve_redistribution(modern, catalog, normal_options)
    normal_elapsed = time.perf_counter() - started

    big = big_scope_plan()
    big_candidates = CandidateOptions(
        room_ids=["room_big"],
        limits=CandidateLimits(
            max_items=50,
            max_candidates_per_item=80,
            max_total_candidates=4000,
        ),
    )
    started = time.perf_counter()
    candidates = generate_candidates(big, catalog, big_candidates)
    candidate_elapsed = time.perf_counter() - started

    big_options = SolverOptions(
        candidates=big_candidates,
        alternatives=1,
        min_diversity_mm=300,
        time_limit_seconds=1,
        random_seed=42,
    )
    started = time.perf_counter()
    big_result = solve_redistribution(big, catalog, big_options)
    big_elapsed = time.perf_counter() - started

    reference = load_plan("apartment_8_rooms_reference")
    deterministic_options = options_for(
        ["room_bath_1"],
        alternatives=2,
        time_limit=30,
    )
    first = solve_redistribution(reference, catalog, deterministic_options)
    second = solve_redistribution(reference, catalog, deterministic_options)
    deterministic = first.model_dump(exclude={"elapsed_ms"}) == second.model_dump(
        exclude={"elapsed_ms"}
    )

    return {
        "determinism": {
            "plan": reference.id,
            "room_ids": ["room_bath_1"],
            "alternatives": len(first.alternatives),
            "equal_except_elapsed": deterministic,
        },
        "normal_room_time_limit_1s": {
            "plan": modern.id,
            "room_ids": ["room_living"],
            "requested_seconds": 1,
            "elapsed_seconds": round(normal_elapsed, 3),
            "status": normal.status,
            "reason": normal.reason,
            "alternatives": len(normal.alternatives),
        },
        "max_scope_candidate_generation": {
            "plan": big.id,
            "items": 50,
            "candidate_count": candidates.stats.candidate_count,
            "conflict_count": candidates.stats.conflict_count,
            "graph_complete": candidates.graph_complete,
            "elapsed_seconds": round(candidate_elapsed, 3),
        },
        "max_scope_solve_time_limit_1s": {
            "plan": big.id,
            "items": 50,
            "requested_seconds": 1,
            "elapsed_seconds": round(big_elapsed, 3),
            "status": big_result.status,
            "reason": big_result.reason,
            "alternatives": len(big_result.alternatives),
            "candidate_count": big_result.stats.candidate_count,
            "conflict_count": big_result.stats.conflict_count,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--scope",
        choices=["all", "homes", "synthetic"],
        default="all",
        help="Limit the audit to the example homes or the synthetic cases.",
    )
    args = parser.parse_args()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    CASES.mkdir(parents=True, exist_ok=True)
    catalog = load_catalog()
    results: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "catalog_version": catalog.catalog_version,
        "engine": {
            "max_rooms": 10,
            "max_items": 50,
            "default_alternatives": 3,
            "default_min_diversity_mm": 300,
            "default_time_limit_s": 90,
        },
        "homes": {},
        "synthetic": {},
    }

    if args.scope in {"all", "homes"}:
        for home_name in ["apartment_8_rooms_reference", "casa_moderna_3_dormitorios"]:
            plan = load_plan(home_name)
            results["homes"][home_name] = run_home(plan, catalog)
        results["performance"] = performance_probes(catalog)

    for case_name, payload in (
        synthetic_cases().items() if args.scope in {"all", "synthetic"} else ()
    ):
        case_path = CASES / f"{case_name}.json"
        case_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        entry: dict[str, Any] = {"path": str(case_path.relative_to(ROOT)).replace("\\", "/")}
        try:
            plan = PlanDocument.model_validate(payload)
        except Exception as exc:
            entry["plan_model_valid"] = False
            entry["plan_model_error"] = str(exc)
            results["synthetic"][case_name] = entry
            continue
        entry["plan_model_valid"] = True
        report = validate_plan_geometry(plan, catalog)
        entry["baseline_validation"] = {
            "valid": report.valid,
            "hard": [
                {"code": violation.code, "message": violation.message}
                for violation in report.hard_violations
            ],
            "quality": [
                {"code": violation.code, "message": violation.message}
                for violation in report.quality_violations
            ],
        }
        room_ids = [plan.rooms[0].id]
        entry["selected_room_ids"] = room_ids
        if case_name == "invalid_geometry_import":
            entry["plan_validation"] = validate_plan(
                plan,
                catalog,
                PlanLimits(),
            ).model_dump(by_alias=True, mode="json")
        if case_name == "preserve_room_function":
            entry["solve"] = run_case(
                plan,
                catalog,
                options_for(
                    room_ids,
                    alternatives=1,
                    time_limit=30,
                    preserve_room_function=False,
                ),
            )
        elif case_name == "pruning_false_infeasible":
            entry["solve_unpruned"] = run_case(
                plan,
                catalog,
                options_for(room_ids, alternatives=1, time_limit=30),
            )
            entry["solve"] = run_case(
                plan,
                catalog,
                options_for(
                    room_ids,
                    alternatives=1,
                    time_limit=30,
                    max_per_item=1,
                    max_total=2,
                    rotations=[90],
                ),
            )
        elif case_name == "empty_scope":
            entry["solve"] = run_case(
                plan,
                catalog,
                options_for(room_ids, alternatives=3, time_limit=30),
            )
        else:
            entry["solve"] = run_case(
                plan,
                catalog,
                options_for(room_ids, alternatives=1, time_limit=30),
            )
        results["synthetic"][case_name] = entry

    out_path = EVIDENCE / "audit-results.json"
    out_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(results, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
