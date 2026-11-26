from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument

from locoloco_solver import (
    CandidateLimits,
    CandidateOptions,
    SolverOptions,
    solve_redistribution,
)

ROOM_A = "room_bed_1"
ROOM_B = "room_bed_2"
DESTINATIONS = {ROOM_A: ROOM_B, ROOM_B: ROOM_A}


def swap_options(alternatives: int = 3) -> SolverOptions:
    return SolverOptions(
        candidates=CandidateOptions(
            room_ids=[ROOM_A, ROOM_B],
            mode="swap",
            limits=CandidateLimits(
                max_candidates_per_item=10,
                max_total_candidates=100,
            ),
        ),
        alternatives=alternatives,
        min_diversity_mm=300,
        time_limit_seconds=20.0,
    )


def mobile_items(plan: PlanDocument) -> list[str]:
    return sorted(
        item.id for item in plan.furniture if not item.locked and item.room_id in DESTINATIONS
    )


def test_swap_moves_every_unlocked_item_and_keeps_locked_furniture(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    result = solve_redistribution(reference_plan, catalog, swap_options(alternatives=3))

    assert result.status == "complete"
    assert result.reason == "OK"
    assert len(result.alternatives) == 3
    selected = set(mobile_items(reference_plan))
    assert selected
    locked = {item.id for item in reference_plan.furniture if item.locked}
    original = {item.id: item for item in reference_plan.furniture}

    for alternative in result.alternatives:
        proposed = {item.id: item for item in alternative.plan.furniture}
        assert set(proposed) == set(original)
        assert len(proposed) == len(alternative.plan.furniture)
        assert alternative.validation.valid is True
        assert alternative.validation.hard_violations == []

        for item_id, before in original.items():
            after = proposed[item_id]
            assert after.id == before.id
            assert after.catalog_id == before.catalog_id
            assert after.pose.width_mm == before.pose.width_mm
            assert after.pose.depth_mm == before.pose.depth_mm
            assert after.height_mm == before.height_mm
            assert after.locked == before.locked
            assert after.label == before.label

            if item_id in locked:
                assert after.room_id == before.room_id
                assert after.pose == before.pose
            elif item_id in selected:
                assert after.room_id == DESTINATIONS[before.room_id]
            else:
                assert after.room_id == before.room_id
                assert after.pose == before.pose

        moves = {move.furniture_id: move for move in alternative.moves}
        assert set(moves) == selected
        assert not locked.intersection(moves)
        for item_id, move in moves.items():
            before = original[item_id]
            assert move.move_type == "swap"
            assert move.from_room_id == before.room_id
            assert move.to_room_id == DESTINATIONS[before.room_id]


def test_swap_moves_both_beds_when_they_are_unlocked(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    plan = reference_plan.model_copy(deep=True)
    for item in plan.furniture:
        if item.id == "f_bed_1":
            item.locked = False

    result = solve_redistribution(plan, catalog, swap_options(alternatives=2))

    assert result.status == "complete"
    assert len(result.alternatives) == 2
    for alternative in result.alternatives:
        proposed = {item.id: item for item in alternative.plan.furniture}
        assert proposed["f_bed_1"].room_id == ROOM_B
        assert proposed["f_bed_2"].room_id == ROOM_A
        assert proposed["f_bed_1"].pose.width_mm == 1600
        assert proposed["f_bed_1"].pose.depth_mm == 2000
        assert proposed["f_bed_2"].pose.width_mm == 1350
        assert proposed["f_bed_2"].pose.depth_mm == 1900


def test_swap_is_infeasible_instead_of_returning_a_partial_exchange(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    plan = reference_plan.model_copy(deep=True)
    bed = next(item for item in plan.furniture if item.id == "f_bed_2")
    bed.pose.width_mm = 6000

    result = solve_redistribution(plan, catalog, swap_options(alternatives=1))

    assert result.status == "infeasible"
    assert result.reason == "NO_CANDIDATES"
    assert result.alternatives == []
    assert any(
        diagnostic.code == "ITEM_NO_CANDIDATES" and diagnostic.furniture_id == "f_bed_2"
        for diagnostic in result.diagnostics
    )


def test_single_room_redistribution_remains_unchanged(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    options = SolverOptions(
        candidates=CandidateOptions(
            room_ids=[ROOM_B],
            mode="redistribute",
            limits=CandidateLimits(
                max_candidates_per_item=10,
                max_total_candidates=100,
            ),
        ),
        alternatives=1,
        min_diversity_mm=300,
        time_limit_seconds=20.0,
    )
    result = solve_redistribution(reference_plan, catalog, options)

    assert result.status == "complete"
    assert len(result.alternatives) == 1
    proposed = {item.id: item for item in result.alternatives[0].plan.furniture}
    for item in reference_plan.furniture:
        if item.room_id == ROOM_B:
            assert proposed[item.id].room_id == ROOM_B
        else:
            assert proposed[item.id].room_id == item.room_id
            assert proposed[item.id].pose == item.pose
