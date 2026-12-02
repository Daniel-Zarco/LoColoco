"""Read-only validation evidence for M2.2 physical constraints.

It runs the public solver API against the two example homes and the M2.1
reproducible cases. It never writes to PostgreSQL and does not touch the UI.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from typing import Any

from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument
from locoloco_geometry.models import GeometryConfig
from locoloco_geometry.shapes import (
    door_swing_zone,
    furniture_footprint,
    opening_access_zone,
    room_polygon,
    use_space_sharing_compatible,
    use_space_zones,
    window_access_zone,
)
from locoloco_geometry.validator import validate_plan_geometry

from locoloco_solver import (
    CandidateLimits,
    CandidateOptions,
    SolverOptions,
    solve_redistribution,
)

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence" / "m2-2"
CASES = ROOT / "docs" / "evidence" / "m2-optimization" / "cases"
CATALOG = ROOT / "data" / "catalog" / "furniture-catalog.json"
EXAMPLES = ROOT / "data" / "examples"
CONFIG = GeometryConfig()


def load_plan(path: Path) -> PlanDocument:
    return PlanDocument.model_validate_json(path.read_text(encoding="utf-8"))


def options(
    room_ids: list[str],
    mode: str = "redistribute",
    alternatives: int = 2,
) -> SolverOptions:
    return SolverOptions(
        candidates=CandidateOptions(
            room_ids=room_ids,
            mode=mode,  # type: ignore[arg-type]
            limits=CandidateLimits(
                max_candidates_per_item=80,
                max_total_candidates=4000,
            ),
        ),
        alternatives=alternatives,
        min_diversity_mm=300,
        time_limit_seconds=90,
        random_seed=42,
    )


def independent_functional_check(
    plan: PlanDocument,
    catalog: Catalog,
    previous: PlanDocument | None = None,
) -> list[str]:
    issues: list[str] = []
    catalog_by_code = {item.code: item for item in catalog.items}
    {room.id: room for room in plan.rooms}
    polygons = {room.id: room_polygon(room) for room in plan.rooms}
    footprints = {item.id: furniture_footprint(item) for item in plan.furniture}
    zones = {
        item.id: use_space_zones(item, catalog_by_code.get(item.catalog_id))
        for item in plan.furniture
    }

    if previous is not None:
        before = {item.id: item for item in previous.furniture}
        current = {item.id: item for item in plan.furniture}
        if set(before) - set(current):
            issues.append("FURNITURE_MISSING")
        if set(current) - set(before):
            issues.append("FURNITURE_ADDED")
        for item_id, original in before.items():
            if not original.locked:
                continue
            current_item = current.get(item_id)
            if current_item is None:
                issues.append("LOCKED_MISSING")
            elif (
                current_item.room_id != original.room_id
                or current_item.pose != original.pose
                or current_item.height_mm != original.height_mm
            ):
                issues.append("LOCKED_MOVED")

    for item in plan.furniture:
        if not polygons[item.room_id].buffer(CONFIG.wall_tolerance_mm).covers(footprints[item.id]):
            issues.append("OUT_OF_ROOM")
        for other in plan.furniture:
            if item.id == other.id or item.room_id != other.room_id:
                continue
            if item.locked and other.locked:
                continue
            first_catalog = catalog_by_code.get(item.catalog_id)
            second_catalog = catalog_by_code.get(other.catalog_id)
            compatible = use_space_sharing_compatible(
                item,
                footprints[item.id],
                zones[item.id],
                first_catalog,
                other,
                footprints[other.id],
                zones[other.id],
                second_catalog,
                CONFIG.overlap_tolerance_mm2,
            )
            if compatible:
                continue
            for zone in zones[item.id].values():
                if zone.intersection(footprints[other.id]).area > CONFIG.overlap_tolerance_mm2:
                    issues.append("USE_SPACE_BLOCKED")
                for other_zone in zones[other.id].values():
                    if zone.intersection(other_zone).area > CONFIG.overlap_tolerance_mm2:
                        issues.append("USE_SPACE_OVERLAP")

    for wall in plan.walls:
        for opening in wall.openings:
            if opening.kind in {"door", "passage"}:
                for room in plan.rooms:
                    access = opening_access_zone(wall, opening, room, CONFIG)
                    if access is not None:
                        clipped = access.intersection(polygons[room.id])
                        for item in plan.furniture:
                            if item.room_id != room.id:
                                continue
                            if (
                                footprints[item.id].intersection(clipped).area
                                > CONFIG.overlap_tolerance_mm2
                            ):
                                issues.append(
                                    "DOOR_BLOCKED" if opening.kind == "door" else "PASSAGE_BLOCKED"
                                )
                    swing = door_swing_zone(wall, opening, room, CONFIG)
                    if swing is not None:
                        clipped_swing = swing.intersection(polygons[room.id])
                        for item in plan.furniture:
                            if item.room_id != room.id:
                                continue
                            if (
                                footprints[item.id].intersection(clipped_swing).area
                                > CONFIG.overlap_tolerance_mm2
                            ):
                                issues.append("DOOR_SWING_BLOCKED")
            elif opening.kind == "window" and opening.sill_mm is not None:
                for room in plan.rooms:
                    window = window_access_zone(wall, opening, room, CONFIG)
                    if window is None:
                        continue
                    clipped_window = window.intersection(polygons[room.id])
                    for item in plan.furniture:
                        if item.room_id != room.id or item.height_mm <= opening.sill_mm:
                            continue
                        if (
                            footprints[item.id].intersection(clipped_window).area
                            > CONFIG.overlap_tolerance_mm2
                        ):
                            issues.append("WINDOW_BLOCKED")
    return sorted(set(issues))


def run_room(
    plan: PlanDocument,
    catalog: Catalog,
    room_ids: list[str],
    mode: str,
    alternatives: int = 2,
) -> dict[str, Any]:
    result = solve_redistribution(plan, catalog, options(room_ids, mode, alternatives))
    alternatives = []
    for alternative in result.alternatives:
        report = validate_plan_geometry(
            alternative.plan,
            catalog,
            previous_plan=plan,
        )
        alternatives.append(
            {
                "score": alternative.score.total,
                "soft": alternative.score.soft_violation_codes,
                "engine_valid": report.valid,
                "engine_hard": sorted({violation.code for violation in report.hard_violations}),
                "functional": independent_functional_check(
                    alternative.plan,
                    catalog,
                    previous=plan,
                ),
                "moves": [move.move_type for move in alternative.moves],
            }
        )
    return {
        "mode": mode,
        "room_ids": room_ids,
        "status": result.status,
        "reason": result.reason,
        "diagnostics": [
            {"code": diagnostic.code, "furniture_id": diagnostic.furniture_id}
            for diagnostic in result.diagnostics
        ],
        "candidate_count": result.stats.candidate_count,
        "conflict_count": result.stats.conflict_count,
        "validation_retries": result.stats.validation_retries,
        "alternatives": alternatives,
    }


def run_home(path: Path, catalog: Catalog) -> dict[str, Any]:
    plan = load_plan(path)
    baseline = validate_plan_geometry(plan, catalog)
    rooms = {}
    for room in plan.rooms:
        rooms[room.id] = run_room(plan, catalog, [room.id], "redistribute")
    swaps = {}
    bedrooms = [room.id for room in plan.rooms if room.type == "bedroom"]
    for first, second in combinations(bedrooms, 2):
        swaps[f"{first}__{second}"] = run_room(
            plan,
            catalog,
            [first, second],
            "swap",
            alternatives=1,
        )
    return {
        "plan": plan.id,
        "name": plan.name,
        "baseline_valid": baseline.valid,
        "baseline_hard": sorted({v.code for v in baseline.hard_violations}),
        "baseline_quality": dict(Counter(v.code for v in baseline.quality_violations)),
        "baseline_functional": independent_functional_check(plan, catalog),
        "rooms": rooms,
        "swaps": swaps,
    }


def run_case(path: Path, catalog: Catalog) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    try:
        plan = PlanDocument.model_validate(payload)
    except ValueError as error:
        return {"plan_model_valid": False, "error": str(error)}
    report = validate_plan_geometry(plan, catalog)
    entry: dict[str, Any] = {
        "plan_model_valid": True,
        "baseline_valid": report.valid,
        "baseline_hard": sorted({v.code for v in report.hard_violations}),
        "baseline_quality": sorted({v.code for v in report.quality_violations}),
        "baseline_functional": independent_functional_check(plan, catalog),
    }
    if plan.rooms:
        entry["solve"] = run_room(plan, catalog, [plan.rooms[0].id], "redistribute")
    return entry


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    catalog = Catalog.model_validate_json(CATALOG.read_text(encoding="utf-8"))
    results: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "catalog_version": catalog.catalog_version,
        "homes": {
            "reference": run_home(EXAMPLES / "apartment_8_rooms_reference.json", catalog),
            "modern": run_home(EXAMPLES / "casa_moderna_3_dormitorios.json", catalog),
        },
        "cases": {},
    }
    for path in sorted(CASES.glob("*.json")):
        results["cases"][path.stem] = run_case(path, catalog)
    (EVIDENCE / "validation-results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(results, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
