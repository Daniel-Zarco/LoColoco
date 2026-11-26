import math
from typing import Any

import pytest
from locoloco_domain.canonical import structure_hash
from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument
from pydantic import ValidationError

from locoloco_solver import (
    SCORING_WEIGHTS,
    CandidateLimits,
    CandidateOptions,
    SolverOptions,
    candidate_footprint,
    generate_candidates,
    score_plan,
    solve_redistribution,
)


def candidate_options(
    room_ids: list[str],
    mode: str = "redistribute",
    max_per_item: int = 10,
    max_total: int = 100,
) -> CandidateOptions:
    return CandidateOptions(
        room_ids=room_ids,
        mode=mode,
        limits=CandidateLimits(
            max_candidates_per_item=max_per_item,
            max_total_candidates=max_total,
        ),
    )


def solver_options(
    room_ids: list[str],
    mode: str = "redistribute",
    alternatives: int = 2,
    min_diversity_mm: int = 300,
    time_limit_seconds: float = 20.0,
) -> SolverOptions:
    return SolverOptions(
        candidates=candidate_options(room_ids, mode),
        alternatives=alternatives,
        min_diversity_mm=min_diversity_mm,
        time_limit_seconds=time_limit_seconds,
    )


def two_large_items_plan() -> PlanDocument:
    def furniture(item_id: str, center_x: int) -> dict[str, Any]:
        return {
            "id": item_id,
            "catalogId": "sofa_3p",
            "roomId": "room_test",
            "label": item_id,
            "pose": {
                "centerMm": [center_x, 1000],
                "widthMm": 2600,
                "depthMm": 2000,
                "rotationDeg": 0,
            },
            "heightMm": 850,
            "locked": False,
        }

    return PlanDocument.model_validate(
        {
            "schemaVersion": "0.1.0",
            "catalogVersion": "2026.10",
            "units": "mm",
            "coordinateSystem": {
                "origin": "top-left",
                "xAxis": "right",
                "yAxis": "down",
                "rotation": "clockwise",
            },
            "id": "plan_two_large_items",
            "name": "Dos muebles incompatibles",
            "rooms": [
                {
                    "id": "room_test",
                    "name": "Salón",
                    "type": "living_room",
                    "polygonMm": [[0, 0], [4000, 0], [4000, 3000], [0, 3000]],
                    "ceilingHeightMm": 2600,
                }
            ],
            "walls": [
                {
                    "id": "wall_south",
                    "startMm": [0, 3000],
                    "endMm": [4000, 3000],
                    "thicknessMm": 100,
                    "heightMm": 2600,
                    "openings": [
                        {
                            "id": "door_main",
                            "kind": "door",
                            "offsetMm": 1600,
                            "widthMm": 800,
                            "heightMm": 2100,
                            "roomId": "room_test",
                        }
                    ],
                }
            ],
            "furniture": [
                furniture("f_sofa_a", 1300),
                furniture("f_sofa_b", 2700),
            ],
        }
    )


def pairwise_diversity(first: PlanDocument, second: PlanDocument, item_ids: list[str]) -> float:
    first_by_id = {item.id: item for item in first.furniture}
    second_by_id = {item.id: item for item in second.furniture}
    total = 0.0
    for item_id in item_ids:
        first_center = first_by_id[item_id].pose.center_mm
        second_center = second_by_id[item_id].pose.center_mm
        total += math.hypot(first_center[0] - second_center[0], first_center[1] - second_center[1])
    return total / len(item_ids)


def test_scoring_uses_fixed_weights_and_returns_breakdown(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    score = score_plan(reference_plan, ["room_living"], catalog)

    weights = SCORING_WEIGHTS
    assert (
        weights.circulation + weights.free_space + weights.functionality + weights.visual_balance
        == pytest.approx(1)
    )
    assert 0 <= score.circulation <= 100
    assert 0 <= score.free_space <= 100
    assert 0 <= score.functionality <= 100
    assert 0 <= score.visual_balance <= 100
    assert 0 <= score.total <= 100
    assert score.total == round(
        score.circulation * weights.circulation
        + score.free_space * weights.free_space
        + score.functionality * weights.functionality
        + score.visual_balance * weights.visual_balance,
        1,
    )
    assert "CLEARANCE_BLOCKED" in score.soft_violation_codes


def test_solver_generates_valid_deterministic_alternatives(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    options = solver_options(["room_living"], alternatives=3)
    first = solve_redistribution(reference_plan, catalog, options)
    second = solve_redistribution(reference_plan, catalog, options)

    assert first.model_dump(exclude={"elapsed_ms"}) == second.model_dump(exclude={"elapsed_ms"})
    assert first.status == "complete"
    assert first.reason == "OK"
    assert len(first.alternatives) == 3
    assert first.stats.alternatives_generated == 3
    assert [alternative.score.total for alternative in first.alternatives] == sorted(
        [alternative.score.total for alternative in first.alternatives],
        reverse=True,
    )

    locked = [item for item in reference_plan.furniture if item.locked]
    selected_items = [
        item.id
        for item in reference_plan.furniture
        if item.room_id == "room_living" and not item.locked
    ]
    for alternative in first.alternatives:
        assert alternative.validation.valid is True
        assert alternative.validation.hard_violations == []
        assert structure_hash(alternative.plan) == structure_hash(reference_plan)
        proposed_by_id = {item.id: item for item in alternative.plan.furniture}
        for item in locked:
            proposed = proposed_by_id[item.id]
            assert proposed.room_id == item.room_id
            assert proposed.pose == item.pose
        assert alternative.score.weights == SCORING_WEIGHTS
    diversities = [alternative.diversity_from_previous_mm for alternative in first.alternatives]
    assert diversities.count(None) <= 1
    assert any(diversity is not None for diversity in diversities)
    for index, alternative in enumerate(first.alternatives[1:], start=1):
        if alternative.diversity_from_previous_mm is not None:
            assert alternative.diversity_from_previous_mm >= options.min_diversity_mm
        for previous in first.alternatives[:index]:
            assert pairwise_diversity(alternative.plan, previous.plan, selected_items) >= 300


def test_conflict_graph_rejects_jointly_incompatible_candidates(
    catalog: Catalog,
) -> None:
    plan = two_large_items_plan()
    options = CandidateOptions(
        room_ids=["room_test"],
        limits=CandidateLimits(max_candidates_per_item=20, max_total_candidates=60),
    )
    candidate_set = generate_candidates(plan, catalog, options)

    assert candidate_set.ready_for_solver is True
    assert all(candidate_set.candidates_by_furniture.values())
    assert candidate_set.conflicts
    by_id = {candidate.id: candidate for candidate in candidate_set.candidates}
    for conflict in candidate_set.conflicts:
        assert conflict.first_furniture_id != conflict.second_furniture_id
        first = by_id[conflict.first_candidate_id]
        second = by_id[conflict.second_candidate_id]
        assert candidate_footprint(first).intersection(candidate_footprint(second)).area > 1.0

    result = solve_redistribution(
        plan,
        catalog,
        SolverOptions(candidates=options, alternatives=1, time_limit_seconds=5),
    )
    assert result.status == "infeasible"
    assert result.reason == "INFEASIBLE"
    assert result.alternatives == []
    assert any(
        diagnostic.code == "INFEASIBLE" and diagnostic.suggestion
        for diagnostic in result.diagnostics
    )


def test_solver_swap_respects_locking_compatibility_and_geometry(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    options = solver_options(
        ["room_bed_1", "room_bed_2"],
        mode="swap",
        alternatives=2,
    )
    result = solve_redistribution(reference_plan, catalog, options)

    assert result.status == "complete"
    assert len(result.alternatives) == 2
    locked = [item for item in reference_plan.furniture if item.locked]
    rooms = {room.id: room for room in reference_plan.rooms}
    catalog_by_code = {item.code: item for item in catalog.items}
    for alternative in result.alternatives:
        assert alternative.validation.valid is True
        assert structure_hash(alternative.plan) == structure_hash(reference_plan)
        proposed_by_id = {item.id: item for item in alternative.plan.furniture}
        for item in locked:
            proposed = proposed_by_id[item.id]
            assert proposed.room_id == item.room_id
            assert proposed.pose == item.pose
        for move in alternative.moves:
            proposed = proposed_by_id[move.furniture_id]
            catalog_item = catalog_by_code[proposed.catalog_id]
            assert rooms[proposed.room_id].type in catalog_item.room_types
        assert any(move.move_type == "swap" for move in alternative.moves)


def test_solver_reports_partial_when_diversity_is_unreachable(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    options = solver_options(
        ["room_living"],
        alternatives=2,
        min_diversity_mm=10_000,
        time_limit_seconds=10,
    )
    result = solve_redistribution(reference_plan, catalog, options)

    assert result.status == "partial"
    assert result.reason == "NO_DIVERSE_SOLUTIONS"
    assert len(result.alternatives) == 1
    assert result.alternatives[0].validation.valid is True
    assert any(diagnostic.code == "NO_DIVERSE_SOLUTIONS" for diagnostic in result.diagnostics)


def test_solver_reports_no_candidates_with_actionable_diagnostic(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    plan = reference_plan.model_copy(deep=True)
    shower = next(item for item in plan.furniture if item.id == "f_shower_bath_1")
    shower.pose.width_mm = 5_000

    result = solve_redistribution(
        plan,
        catalog,
        solver_options(["room_bath_1"], alternatives=2, time_limit_seconds=5),
    )

    assert result.status == "infeasible"
    assert result.reason == "NO_CANDIDATES"
    assert result.alternatives == []
    diagnostic = next(
        diagnostic for diagnostic in result.diagnostics if diagnostic.code == "ITEM_NO_CANDIDATES"
    )
    assert diagnostic.furniture_id == "f_shower_bath_1"
    assert diagnostic.suggestion


def test_solver_options_validate_alternatives_diversity_and_time() -> None:
    candidates = candidate_options(["room_living"])
    with pytest.raises(ValidationError):
        SolverOptions(candidates=candidates, alternatives=4)
    with pytest.raises(ValidationError):
        SolverOptions(candidates=candidates, min_diversity_mm=0)
    with pytest.raises(ValidationError):
        SolverOptions(candidates=candidates, time_limit_seconds=0)


def test_solver_does_not_silently_ignore_limit_starvation(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    options = SolverOptions(
        candidates=CandidateOptions(
            room_ids=["room_living"],
            limits=CandidateLimits(
                max_candidates_per_item=10,
                max_total_candidates=1,
            ),
        ),
        alternatives=1,
        time_limit_seconds=5,
    )
    candidate_set = generate_candidates(reference_plan, catalog, options.candidates)
    result = solve_redistribution(reference_plan, catalog, options)

    assert candidate_set.ready_for_solver is False
    assert result.status == "infeasible"
    assert result.reason == "NO_CANDIDATES"
    assert result.alternatives == []
    assert any(diagnostic.code == "ITEM_NO_CANDIDATES" for diagnostic in result.diagnostics)
