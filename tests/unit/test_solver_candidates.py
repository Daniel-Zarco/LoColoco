import pytest
from locoloco_domain.canonical import structure_hash
from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument
from pydantic import ValidationError
from shapely.geometry import box

from locoloco_geometry import FixedObstacle, furniture_footprint, room_polygon
from locoloco_solver import (
    CandidateLimits,
    CandidateOptions,
    CandidateSet,
    build_conflict_graph,
    candidate_footprint,
    generate_candidates,
)


def small_limits(max_per_item: int = 20, max_total: int = 300) -> CandidateLimits:
    return CandidateLimits(
        max_candidates_per_item=max_per_item,
        max_total_candidates=max_total,
    )


def test_reference_generation_is_deterministic_and_filtered(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    options = CandidateOptions(room_ids=["room_living"], limits=small_limits())
    first = generate_candidates(reference_plan, catalog, options)
    second = generate_candidates(reference_plan, catalog, options)

    assert first == second
    assert first.structure_hash == structure_hash(reference_plan)
    assert first.ready_for_solver is True
    assert first.graph_complete is True
    assert first.stats.selected_rooms == 1
    assert first.stats.selected_items == 7
    assert first.stats.locked_items == 1
    assert set(first.candidates_by_furniture) == {
        "f_armchair_living",
        "f_bookshelf_living",
        "f_coffee_living",
        "f_dining_chair_1",
        "f_dining_chair_2",
        "f_sofa_living",
        "f_tv_living",
    }
    assert "f_dining_living" not in first.candidates_by_furniture
    assert len({candidate.id for candidate in first.candidates}) == len(first.candidates)

    by_id = {candidate.id: candidate for candidate in first.candidates}
    assert all(candidate.room_id == "room_living" for candidate in first.candidates)
    assert all(candidate.source_room_id == "room_living" for candidate in first.candidates)
    assert all(candidate_footprint(candidate).is_valid for candidate in first.candidates)

    kitchen = room_polygon(reference_plan.rooms[0])
    locked_footprints = [
        furniture_footprint(item) for item in reference_plan.furniture if item.locked
    ]
    for candidate in first.candidates:
        footprint = candidate_footprint(candidate)
        assert kitchen.buffer(10).covers(footprint)
        for locked in locked_footprints:
            assert footprint.intersection(locked).area <= 1.0

    original_sofa = next(
        candidate
        for candidate in first.candidates
        if candidate.furniture_id == "f_sofa_living" and candidate.anchor == "original"
    )
    assert original_sofa.pose.center_mm == [2600, 550]

    assert first.conflicts
    for conflict in first.conflicts:
        assert conflict.room_id == "room_living"
        assert conflict.first_candidate_id in by_id
        assert conflict.second_candidate_id in by_id
        assert conflict.first_furniture_id != conflict.second_furniture_id
    assert first.quality_counts.get("CLEARANCE_BLOCKED", 0) > 0


def test_rotations_snap_and_anchor_generation_are_configurable(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    options = CandidateOptions(
        room_ids=["room_bed_2"],
        rotations=[0, 90],
        wall_step_mm=200,
        grid_step_mm=400,
        snap_mm=50,
        limits=small_limits(max_per_item=30),
    )
    result = generate_candidates(reference_plan, catalog, options)

    assert result.ready_for_solver is True
    assert {candidate.pose.rotation_deg for candidate in result.candidates} <= {0, 90}
    assert any(candidate.pose.rotation_deg == 90 for candidate in result.candidates)
    assert all(candidate.pose.center_mm[0] % 50 == 0 for candidate in result.candidates)
    assert all(candidate.pose.center_mm[1] % 50 == 0 for candidate in result.candidates)
    assert all(
        candidate.anchor in {"original", "wall", "corner", "center", "grid"}
        for candidate in result.candidates
    )


def test_locked_furniture_is_an_obstacle_and_never_generated(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    result = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(room_ids=["room_bed_1"], limits=small_limits()),
    )

    assert result.stats.locked_items == 2
    assert set(result.candidates_by_furniture) == {"f_dresser_1", "f_nightstand_1"}
    locked = [
        furniture_footprint(item)
        for item in reference_plan.furniture
        if item.locked and item.room_id == "room_bed_1"
    ]
    for candidate in result.candidates:
        footprint = candidate_footprint(candidate)
        for locked_footprint in locked:
            assert footprint.intersection(locked_footprint).area <= 1.0
    assert result.rejection_counts.get("OBSTACLE_COLLISION", 0) > 0


def test_swap_generates_candidates_only_in_the_opposite_room(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    result = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_bed_1", "room_bed_2"],
            mode="swap",
            limits=small_limits(),
        ),
    )

    assert result.mode == "swap"
    assert result.room_ids == ["room_bed_1", "room_bed_2"]
    assert result.ready_for_solver is True
    assert result.candidates_by_furniture
    by_id = {item.id: item for item in reference_plan.furniture}
    for furniture_id, candidate_ids in result.candidates_by_furniture.items():
        source = by_id[furniture_id].room_id
        expected = "room_bed_2" if source == "room_bed_1" else "room_bed_1"
        target_rooms = {
            candidate.room_id for candidate in result.candidates if candidate.id in candidate_ids
        }
        assert target_rooms == {expected}


def test_redistribute_with_two_rooms_keeps_items_in_source_room(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    result = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_bed_1", "room_bed_2"],
            limits=small_limits(),
        ),
    )

    assert result.mode == "redistribute"
    assert all(candidate.room_id == candidate.source_room_id for candidate in result.candidates)
    assert {candidate.room_id for candidate in result.candidates} == {
        "room_bed_1",
        "room_bed_2",
    }
    assert result.ready_for_solver is True


def test_swap_enforces_room_type_compatibility(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    result = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_bed_1", "room_bath_1"],
            mode="swap",
            limits=small_limits(),
        ),
    )

    assert result.ready_for_solver is False
    assert result.candidates == []
    assert result.stats.locked_items == 4
    assert result.rejection_counts.get("ROOM_TYPE_INCOMPATIBLE", 0) > 0
    assert all(candidate_ids == [] for candidate_ids in result.candidates_by_furniture.values())
    assert sum(diagnostic.code == "ITEM_NO_CANDIDATES" for diagnostic in result.diagnostics) == 3


def test_candidate_limits_and_pruning_are_applied(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    per_item = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_living"],
            limits=small_limits(max_per_item=2, max_total=100),
        ),
    )
    assert per_item.stats.candidate_count == 14
    assert all(len(ids) <= 2 for ids in per_item.candidates_by_furniture.values())
    assert per_item.stats.pruned_count > 0
    assert per_item.ready_for_solver is True

    total = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_living"],
            limits=small_limits(max_per_item=80, max_total=8),
        ),
    )
    assert total.stats.candidate_count == 8
    assert total.stats.pruned_count > 0
    assert total.ready_for_solver is True

    starved = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_living"],
            limits=small_limits(max_per_item=20, max_total=1),
        ),
    )
    assert starved.stats.candidate_count == 1
    assert starved.ready_for_solver is False
    assert sum(diagnostic.code == "ITEM_NO_CANDIDATES" for diagnostic in starved.diagnostics) == 6


def test_scope_and_rejection_limits_return_structured_diagnostics(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    rooms_exceeded = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_living"],
            limits=CandidateLimits(max_rooms=2),
        ),
    )
    assert rooms_exceeded.candidates == []
    assert rooms_exceeded.ready_for_solver is False
    assert any(diagnostic.code == "SCOPE_EXCEEDED" for diagnostic in rooms_exceeded.diagnostics)

    items_exceeded = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_living"],
            limits=CandidateLimits(max_items=10),
        ),
    )
    assert items_exceeded.candidates == []
    assert any(diagnostic.code == "SCOPE_EXCEEDED" for diagnostic in items_exceeded.diagnostics)

    capped_rejections = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_living"],
            limits=CandidateLimits(
                max_candidates_per_item=10,
                max_total_candidates=50,
                max_rejections_per_item=1,
            ),
        ),
    )
    rejected_by_item: dict[str, int] = {}
    for rejected in capped_rejections.rejected:
        rejected_by_item[rejected.furniture_id] = rejected_by_item.get(rejected.furniture_id, 0) + 1
    assert all(count <= 1 for count in rejected_by_item.values())
    assert capped_rejections.stats.rejected_count > len(capped_rejections.rejected)


def test_conflict_limit_truncates_the_graph(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    result = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_living"],
            limits=CandidateLimits(
                max_candidates_per_item=20,
                max_total_candidates=60,
                max_conflict_pairs=1,
            ),
        ),
    )

    assert len(result.conflicts) == 1
    assert result.graph_complete is False
    assert result.ready_for_solver is False
    assert any(diagnostic.code == "CONFLICT_LIMIT_EXCEEDED" for diagnostic in result.diagnostics)

    conflicts, complete = build_conflict_graph(result.candidates, max_pairs=0)
    assert conflicts == []
    assert complete is False


def test_missing_room_and_empty_scope_are_reported(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    missing = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(room_ids=["room_missing"]),
    )
    assert missing.candidates == []
    assert missing.ready_for_solver is False
    assert missing.diagnostics[0].code == "ROOM_NOT_FOUND"

    empty = generate_candidates(
        reference_plan.model_copy(update={"furniture": []}),
        catalog,
        CandidateOptions(room_ids=["room_hall"]),
    )
    assert empty.candidates == []
    assert empty.ready_for_solver is False
    assert empty.stats.selected_items == 0
    assert any(
        diagnostic.code == "NO_ITEMS_IN_SCOPE" and diagnostic.severity == "hard"
        for diagnostic in empty.diagnostics
    )


def test_item_without_candidates_is_diagnosed(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    plan = reference_plan.model_copy(deep=True)
    shower = next(item for item in plan.furniture if item.id == "f_shower_bath_1")
    shower.pose.width_mm = 5_000

    result = generate_candidates(
        plan,
        catalog,
        CandidateOptions(room_ids=["room_bath_1"], limits=small_limits()),
    )

    assert result.candidates == []
    assert result.ready_for_solver is False
    assert result.rejection_counts.get("OUT_OF_ROOM", 0) > 0
    assert any(
        diagnostic.code == "ITEM_NO_CANDIDATES" and diagnostic.furniture_id == "f_shower_bath_1"
        for diagnostic in result.diagnostics
    )


def test_candidate_quality_records_clearance_conflicts(
    sample_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    result = generate_candidates(
        sample_plan,
        catalog,
        CandidateOptions(
            room_ids=["room_living"],
            limits=small_limits(max_per_item=10, max_total=100),
        ),
    )

    assert result.ready_for_solver is True
    assert (
        result.rejection_counts.get("USE_SPACE_BLOCKED", 0)
        + result.rejection_counts.get("USE_SPACE_OVERLAP", 0)
        > 0
    )


def test_external_fixed_obstacles_are_filtered(
    reference_plan: PlanDocument,
    catalog: Catalog,
) -> None:
    obstacle = FixedObstacle("column", box(2400, 1800, 2600, 2000))
    result = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(room_ids=["room_living"], limits=small_limits()),
        obstacles=[obstacle],
    )

    assert result.ready_for_solver is True
    assert result.rejection_counts.get("OBSTACLE_COLLISION", 0) > 0
    for candidate in result.candidates:
        assert candidate_footprint(candidate).intersection(obstacle.polygon).area <= 1.0


def test_candidate_set_round_trips_through_json(
    reference_plan: PlanDocument, catalog: Catalog
) -> None:
    result = generate_candidates(
        reference_plan,
        catalog,
        CandidateOptions(room_ids=["room_bath_2"], limits=small_limits(max_per_item=5)),
    )
    payload = result.model_dump(by_alias=True, mode="json")

    assert CandidateSet.model_validate(payload) == result


def test_candidate_options_validate_scope_and_rotations() -> None:
    with pytest.raises(ValidationError):
        CandidateOptions(room_ids=["room_a"], mode="swap")
    with pytest.raises(ValidationError):
        CandidateOptions(room_ids=["room_a", "room_a"])
    with pytest.raises(ValidationError):
        CandidateOptions(room_ids=["room_a"], rotations=[])
    with pytest.raises(ValidationError):
        CandidateLimits(max_total_candidates=0)
