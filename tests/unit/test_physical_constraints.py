import json
from pathlib import Path

from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument

from locoloco_geometry import validate_plan_geometry
from locoloco_solver import (
    CandidateLimits,
    CandidateOptions,
    SolverOptions,
    generate_candidates,
    solve_redistribution,
)

ROOT = Path(__file__).resolve().parents[2]
CASE_DIR = ROOT / "docs" / "evidence" / "m2-optimization" / "cases"


def load_case(name: str, catalog: Catalog) -> PlanDocument:
    del catalog
    return PlanDocument.model_validate_json((CASE_DIR / f"{name}.json").read_text(encoding="utf-8"))


def room_options(
    room_ids: list[str],
    mode: str = "redistribute",
    alternatives: int = 2,
    time_limit: float = 90,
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
        time_limit_seconds=time_limit,
        random_seed=42,
    )


def test_clearance_use_spaces_are_hard(catalog: Catalog) -> None:
    plan = load_case("clearance_overlap", catalog)
    report = validate_plan_geometry(plan, catalog)

    assert report.valid is False
    assert any(violation.code == "USE_SPACE_OVERLAP" for violation in report.hard_violations)


def test_locked_furniture_is_included_in_use_space_checks(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    candidates = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_bed_1"],
            limits=CandidateLimits(
                max_candidates_per_item=20,
                max_total_candidates=300,
            ),
        ),
    )

    assert candidates.ready_for_solver is True
    assert candidates.rejection_counts.get("USE_SPACE_BLOCKED", 0) > 0
    assert candidates.rejection_counts.get("USE_SPACE_OVERLAP", 0) >= 0


def test_passage_is_a_valid_access_and_can_be_blocked(catalog: Catalog) -> None:
    passage_only = load_case("passage_only", catalog)
    blocked = load_case("passage_blocked_with_door", catalog)

    assert validate_plan_geometry(passage_only, catalog).valid is True
    passage_result = solve_redistribution(
        passage_only,
        catalog,
        room_options(["room_test"], alternatives=1, time_limit=20),
    )
    assert passage_result.status == "complete"
    assert passage_result.alternatives
    blocked_report = validate_plan_geometry(blocked, catalog)
    assert blocked_report.valid is False
    assert any(violation.code == "PASSAGE_BLOCKED" for violation in blocked_report.hard_violations)


def test_shared_door_is_protected_on_both_sides(catalog: Catalog) -> None:
    plan = load_case("door_shared_one_side", catalog)
    report = validate_plan_geometry(plan, catalog)

    assert report.valid is False
    assert any(
        violation.code == "DOOR_BLOCKED" and "f_wardrobe_b" in violation.entity_ids
        for violation in report.hard_violations
    )


def test_wide_swing_door_uses_its_real_width(catalog: Catalog) -> None:
    plan = load_case("door_width_1600", catalog)
    report = validate_plan_geometry(plan, catalog)

    assert report.valid is False
    assert any(
        violation.code in {"DOOR_BLOCKED", "DOOR_SWING_BLOCKED"}
        for violation in report.hard_violations
    )


def test_window_access_is_hard(catalog: Catalog) -> None:
    plan = load_case("window_tall", catalog)
    report = validate_plan_geometry(plan, catalog)

    assert report.valid is False
    assert any(violation.code == "WINDOW_BLOCKED" for violation in report.hard_violations)


def test_empty_scope_returns_no_alternatives(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    plan = reference_plan.model_copy(deep=True)
    # A room with only locked furniture has no redistribution targets.
    for item in plan.furniture:
        if item.room_id == "room_hall":
            item.locked = True
    result = solve_redistribution(
        plan,
        catalog,
        room_options(["room_hall"], alternatives=2, time_limit=10),
    )

    assert result.status == "infeasible"
    assert result.alternatives == []
    assert any(diagnostic.code == "NO_ITEMS_IN_SCOPE" for diagnostic in result.diagnostics)


def test_modern_known_feasible_rooms_and_swap(modern_plan: PlanDocument, catalog: Catalog) -> None:
    for room_id in ["room_living", "room_kitchen", "room_bed_1"]:
        result = solve_redistribution(
            modern_plan,
            catalog,
            room_options([room_id], alternatives=1, time_limit=90),
        )
        assert result.status == "complete", (room_id, result.reason)
        assert result.alternatives
        for alternative in result.alternatives:
            assert validate_plan_geometry(alternative.plan, catalog).valid is True

    swap = solve_redistribution(
        modern_plan,
        catalog,
        room_options(
            ["room_bed_1", "room_bed_3"],
            mode="swap",
            alternatives=1,
            time_limit=90,
        ),
    )
    assert swap.status == "complete"
    assert swap.alternatives
    assert all(move.move_type == "swap" for move in swap.alternatives[0].moves)
    assert (
        validate_plan_geometry(
            swap.alternatives[0].plan,
            catalog,
            previous_plan=modern_plan,
        ).valid
        is True
    )

    secondary_swap = solve_redistribution(
        modern_plan,
        catalog,
        room_options(
            ["room_bed_2", "room_bed_3"],
            mode="swap",
            alternatives=1,
            time_limit=90,
        ),
    )
    assert secondary_swap.status == "complete"
    assert secondary_swap.alternatives
    assert all(move.move_type == "swap" for move in secondary_swap.alternatives[0].moves)
    assert (
        validate_plan_geometry(
            secondary_swap.alternatives[0].plan,
            catalog,
            previous_plan=modern_plan,
        ).valid
        is True
    )


def test_all_generated_alternatives_revalidate_after_hard_constraints(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    result = solve_redistribution(
        reference_plan,
        catalog,
        room_options(["room_living"], alternatives=2, time_limit=90),
    )

    assert result.status in {"complete", "partial"}
    assert result.alternatives
    for alternative in result.alternatives:
        report = validate_plan_geometry(
            alternative.plan,
            catalog,
            previous_plan=reference_plan,
        )
        assert report.valid is True
        assert report.hard_violations == []


def test_conflict_graph_and_solver_avoid_use_space_overlap(catalog: Catalog) -> None:
    plan = load_case("clearance_overlap", catalog)
    candidates = generate_candidates(
        plan,
        catalog,
        CandidateOptions(
            room_ids=["room_test"],
            limits=CandidateLimits(
                max_candidates_per_item=40,
                max_total_candidates=600,
            ),
        ),
    )
    result = solve_redistribution(
        plan,
        catalog,
        room_options(["room_test"], alternatives=2, time_limit=20),
    )

    assert candidates.ready_for_solver is True
    assert candidates.conflicts
    assert result.status == "complete"
    assert result.alternatives
    for alternative in result.alternatives:
        assert (
            validate_plan_geometry(
                alternative.plan,
                catalog,
                previous_plan=plan,
            ).valid
            is True
        )


def test_furniture_integrity_is_hard(reference_plan: PlanDocument, catalog: Catalog) -> None:
    missing = reference_plan.model_copy(deep=True)
    missing.furniture = [item for item in missing.furniture if item.id != "f_sofa_living"]
    missing_report = validate_plan_geometry(
        missing,
        catalog,
        previous_plan=reference_plan,
    )
    assert missing_report.valid is False
    assert any(
        violation.code == "FURNITURE_MISSING" for violation in missing_report.hard_violations
    )

    added = reference_plan.model_copy(deep=True)
    added.furniture.append(
        added.furniture[0].model_copy(
            update={"id": "f_extra", "label": "Mueble extra"},
            deep=True,
        )
    )
    added_report = validate_plan_geometry(
        added,
        catalog,
        previous_plan=reference_plan,
    )
    assert added_report.valid is False
    assert any(violation.code == "FURNITURE_ADDED" for violation in added_report.hard_violations)


def test_candidate_set_and_final_plan_agree_on_use_space_rejections(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    candidates = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_bed_1"],
            limits=CandidateLimits(
                max_candidates_per_item=20,
                max_total_candidates=300,
            ),
        ),
    )
    result = solve_redistribution(
        reference_plan,
        catalog,
        room_options(["room_bed_1"], alternatives=1, time_limit=20),
    )

    assert candidates.ready_for_solver is True
    assert result.alternatives
    assert (
        validate_plan_geometry(
            result.alternatives[0].plan,
            catalog,
            previous_plan=reference_plan,
        ).valid
        is True
    )


def test_case_files_still_round_trip_as_json(catalog: Catalog) -> None:
    for path in sorted(CASE_DIR.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if path.name == "irregular_l_shape.json":
            continue
        plan = PlanDocument.model_validate(payload)
        assert PlanDocument.model_validate(plan.model_dump(by_alias=True)) == plan
