from collections.abc import Sequence
from dataclasses import dataclass
from statistics import pstdev

from spacemind_domain.catalog import Catalog
from spacemind_domain.plan import PlanDocument
from spacemind_geometry.models import (
    FixedObstacle,
    GeometryConfig,
    GeometryReport,
)
from spacemind_geometry.shapes import furniture_footprint, room_polygon
from spacemind_geometry.validator import validate_plan_geometry

from spacemind_solver.models import (
    AlternativeScore,
    CandidateAnchor,
    ScoringWeights,
)

SCORING_WEIGHTS = ScoringWeights()

_SOFT_WEIGHTS = {
    "WALL_AFFINITY": 4.0,
    "CLEARANCE_BLOCKED": 5.0,
    "WINDOW_BLOCKED": 8.0,
}
_DEFAULT_SOFT_WEIGHT = 3.0


@dataclass(frozen=True)
class LocalCandidateScores:
    circulation: int
    free_space: int
    functionality: int
    visual_balance: int
    quality_score: int
    objective_score: int


def _clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


def _round1(value: float) -> float:
    return round(_clamp(value), 1)


def _weighted_total(
    circulation: float,
    free_space: float,
    functionality: float,
    visual_balance: float,
) -> float:
    weights = SCORING_WEIGHTS
    return _round1(
        circulation * weights.circulation
        + free_space * weights.free_space
        + functionality * weights.functionality
        + visual_balance * weights.visual_balance
    )


def local_candidate_scores(
    anchor: CandidateAnchor,
    quality_codes: Sequence[str],
    door_distance_mm: float,
) -> LocalCandidateScores:
    codes = set(quality_codes)
    circulation = _clamp(60.0 + min(40.0, max(0.0, door_distance_mm) / 25.0))
    free_space = 100.0
    if "CLEARANCE_BLOCKED" in codes:
        free_space -= 25.0
    if "WINDOW_BLOCKED" in codes:
        free_space -= 10.0
    functionality = 100.0
    if "WALL_AFFINITY" in codes:
        functionality -= 25.0
    if "CLEARANCE_BLOCKED" in codes:
        functionality -= 30.0
    if "WINDOW_BLOCKED" in codes:
        functionality -= 35.0
    visual_balance = {
        "original": 100.0,
        "wall": 90.0,
        "corner": 75.0,
        "center": 80.0,
        "grid": 50.0,
    }[anchor]
    weighted = _weighted_total(
        circulation,
        _clamp(free_space),
        _clamp(functionality),
        visual_balance,
    )
    return LocalCandidateScores(
        circulation=round(circulation),
        free_space=round(_clamp(free_space)),
        functionality=round(_clamp(functionality)),
        visual_balance=round(visual_balance),
        quality_score=round(weighted),
        objective_score=round(weighted * 10),
    )


def score_plan(
    plan: PlanDocument,
    room_ids: Sequence[str],
    catalog: Catalog | None = None,
    report: GeometryReport | None = None,
    obstacles: Sequence[FixedObstacle] = (),
    geometry_config: GeometryConfig | None = None,
) -> AlternativeScore:
    if report is None:
        if catalog is None:
            raise ValueError("se requiere catálogo o un informe geométrico para puntuar")
        report = validate_plan_geometry(
            plan,
            catalog,
            obstacles=obstacles,
            config=geometry_config,
        )

    selected_room_ids = set(room_ids)
    metrics = [report.rooms[room_id] for room_id in room_ids if room_id in report.rooms]
    if not metrics:
        return AlternativeScore(
            circulation=0.0,
            free_space=0.0,
            functionality=0.0,
            visual_balance=0.0,
            total=0.0,
        )

    passable = sum(min(1.0, metric.passable_ratio / 0.4) for metric in metrics) / len(metrics)
    connected = sum(
        1.0 if metric.free_connected and metric.connected and metric.min_aisle_ok else 0.0
        for metric in metrics
    ) / len(metrics)
    circulation = round((passable * 0.7 + connected * 0.3) * 100.0, 1)

    free_ratio = sum(metric.free_ratio for metric in metrics) / len(metrics)
    quality = [
        violation
        for violation in report.quality_violations
        if violation.room_id in selected_room_ids
    ]
    mobile = [
        furniture
        for furniture in plan.furniture
        if not furniture.locked and furniture.room_id in selected_room_ids
    ]
    mobile_count = max(1, len(mobile))
    clearance_count = sum(1 for violation in quality if violation.code == "CLEARANCE_BLOCKED")
    free_penalty = min(20.0, (clearance_count / mobile_count) * 20.0)
    free_space = _round1(min(100.0, (free_ratio / 0.6) * 100.0) - free_penalty)

    soft_units = sum(
        _SOFT_WEIGHTS.get(violation.code, _DEFAULT_SOFT_WEIGHT) for violation in quality
    )
    functionality = round(
        _clamp(100.0 - min(60.0, (soft_units / mobile_count) * 40.0)),
        1,
    )

    rooms = {room.id: room for room in plan.rooms}
    config = geometry_config or report.config
    aligned = 0
    for furniture in mobile:
        room = rooms.get(furniture.room_id)
        if room is None:
            continue
        distance = furniture_footprint(furniture).distance(room_polygon(room).boundary)
        if distance <= config.wall_tolerance_mm:
            aligned += 1
    alignment = 100.0 * aligned / mobile_count
    free_ratios = [metric.free_ratio for metric in metrics]
    balance = 100.0 if len(free_ratios) < 2 else _clamp(100.0 - pstdev(free_ratios) * 200.0)
    visual_balance = round(alignment * 0.7 + balance * 0.3, 1)

    circulation = _round1(circulation)
    free_space = _round1(free_space)
    functionality = _round1(functionality)
    visual_balance = _round1(visual_balance)
    return AlternativeScore(
        circulation=circulation,
        free_space=free_space,
        functionality=functionality,
        visual_balance=visual_balance,
        total=_weighted_total(
            circulation,
            free_space,
            functionality,
            visual_balance,
        ),
        soft_violation_codes=sorted({violation.code for violation in quality}),
    )
