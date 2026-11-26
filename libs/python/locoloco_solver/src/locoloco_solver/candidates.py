import hashlib
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from locoloco_domain.canonical import structure_hash
from locoloco_domain.catalog import Catalog, CatalogItem
from locoloco_domain.plan import Furniture, PlanDocument, Pose, Room, RotationDeg
from locoloco_geometry.models import FixedObstacle
from locoloco_geometry.shapes import (
    clearance_zones,
    door_access_zone,
    effective_clearance,
    furniture_footprint,
    room_polygon,
    window_access_zone,
)
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from locoloco_solver.models import (
    Candidate,
    CandidateAnchor,
    CandidateConflict,
    CandidateDiagnostic,
    CandidateOptions,
    CandidateSet,
    CandidateStats,
    DiagnosticSeverity,
    RejectedCandidate,
)
from locoloco_solver.scoring import LocalCandidateScores, local_candidate_scores

_SPATIAL_CELL_MM = 250
_ANCHOR_PRIORITY = {
    "original": 0,
    "wall": 1,
    "corner": 2,
    "center": 3,
    "grid": 4,
}
_WALL_ROTATIONS: tuple[tuple[str, RotationDeg], ...] = (
    ("north", 0),
    ("south", 180),
    ("west", 270),
    ("east", 90),
)


@dataclass(frozen=True)
class _WindowAccess:
    zone: BaseGeometry
    sill_mm: int


@dataclass(frozen=True)
class _PreparedRoom:
    room: Room
    polygon: Polygon
    door_zones: tuple[BaseGeometry, ...]
    window_zones: tuple[_WindowAccess, ...]


@dataclass(frozen=True)
class _ValidatedCandidate:
    candidate: Candidate
    footprint: Polygon


class _RejectionLog:
    def __init__(self, max_per_item: int) -> None:
        self.max_per_item = max_per_item
        self.entries: list[RejectedCandidate] = []
        self.counts: Counter[str] = Counter()
        self.per_item: Counter[str] = Counter()

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    def add(
        self,
        furniture: Furniture,
        target_room: Room,
        pose: Pose,
        anchor: CandidateAnchor,
        anchor_id: str | None,
        code: str,
        message: str,
        measured: float | None = None,
        limit: float | None = None,
        unit: str | None = None,
    ) -> None:
        self.counts[code] += 1
        self.per_item[furniture.id] += 1
        if self.per_item[furniture.id] > self.max_per_item:
            return
        self.entries.append(
            RejectedCandidate(
                furniture_id=furniture.id,
                source_room_id=furniture.room_id,
                target_room_id=target_room.id,
                pose=pose,
                anchor=anchor,
                anchor_id=anchor_id,
                code=code,
                message=message,
                measured=measured,
                limit=limit,
                unit=unit,
            )
        )


def _snap(value: float, snap_mm: int) -> int:
    magnitude = math.floor(abs(value) / snap_mm + 0.5) * snap_mm
    return -magnitude if value < 0 else magnitude


def _step_positions(start: float, end: float, step: int, snap_mm: int) -> list[int]:
    if start > end:
        return []
    first = _snap(start, snap_mm)
    last = _snap(end, snap_mm)
    positions = {value for value in (first, last) if start <= value <= end}
    value = first
    while value <= last:
        if start <= value <= end:
            positions.add(value)
        value += step
    return sorted(positions)


def _rotated_size(width: int, depth: int, rotation: RotationDeg) -> tuple[int, int]:
    if rotation in {90, 270}:
        return depth, width
    return width, depth


def _coordinate_token(value: int) -> str:
    if value < 0:
        return f"n{abs(value)}"
    return str(value)


def _candidate_id(furniture_id: str, room_id: str, pose: Pose) -> str:
    x, y = pose.center_mm
    raw = (
        f"cand:{furniture_id}:{room_id}:{pose.rotation_deg}:"
        f"{_coordinate_token(x)}:{_coordinate_token(y)}"
    )
    if len(raw) <= 128:
        return raw
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return f"cand:{digest}"


def _footprint(pose: Pose) -> Polygon:
    half_width = pose.width_mm / 2
    half_depth = pose.depth_mm / 2
    center_x = float(pose.center_mm[0])
    center_y = float(pose.center_mm[1])
    radians = math.radians(pose.rotation_deg)
    cos = math.cos(radians)
    sin = math.sin(radians)
    corners = [
        (-half_width, -half_depth),
        (half_width, -half_depth),
        (half_width, half_depth),
        (-half_width, half_depth),
    ]
    return Polygon(
        [
            (
                center_x + x * cos - y * sin,
                center_y + x * sin + y * cos,
            )
            for x, y in corners
        ]
    )


def candidate_footprint(candidate: Candidate) -> Polygon:
    return _footprint(candidate.pose)


def _pose(
    center: tuple[int, int],
    item: Furniture,
    rotation: RotationDeg,
) -> Pose:
    return Pose(
        center_mm=[center[0], center[1]],
        width_mm=item.pose.width_mm,
        depth_mm=item.pose.depth_mm,
        rotation_deg=rotation,
    )


def _prepare_room(plan: PlanDocument, room: Room, options: CandidateOptions) -> _PreparedRoom:
    polygon = room_polygon(room)
    door_zones: list[BaseGeometry] = []
    window_zones: list[_WindowAccess] = []
    for wall in plan.walls:
        for opening in wall.openings:
            if opening.room_id != room.id:
                continue
            if opening.kind == "door":
                zone = door_access_zone(wall, opening, room, options.geometry_config)
                if zone is not None:
                    clipped = zone.intersection(polygon)
                    if clipped.area > 0:
                        door_zones.append(clipped)
            elif opening.kind == "window" and opening.sill_mm is not None:
                zone = window_access_zone(wall, opening, room, options.geometry_config)
                if zone is not None:
                    clipped = zone.intersection(polygon)
                    if clipped.area > 0:
                        window_zones.append(_WindowAccess(zone=clipped, sill_mm=opening.sill_mm))
    return _PreparedRoom(
        room=room,
        polygon=polygon,
        door_zones=tuple(door_zones),
        window_zones=tuple(window_zones),
    )


def _anchor_poses(
    item: Furniture,
    source_room: Room,
    target_room: Room,
    prepared: _PreparedRoom,
    options: CandidateOptions,
) -> list[tuple[Pose, CandidateAnchor, str | None]]:
    rotations = sorted(set(options.rotations))
    min_x, min_y, max_x, max_y = prepared.polygon.bounds
    anchors: list[tuple[Pose, CandidateAnchor, str | None]] = []
    seen: set[tuple[int, int, int]] = set()

    def add(
        center: tuple[int, int],
        rotation: RotationDeg,
        anchor: CandidateAnchor,
        anchor_id: str,
    ) -> None:
        key = (center[0], center[1], rotation)
        if key in seen:
            return
        seen.add(key)
        anchors.append((_pose(center, item, rotation), anchor, anchor_id))

    if target_room.id == source_room.id and item.pose.rotation_deg in rotations:
        add(
            (item.pose.center_mm[0], item.pose.center_mm[1]),
            item.pose.rotation_deg,
            "original",
            "current",
        )

    for direction, rotation in _WALL_ROTATIONS:
        if rotation not in rotations:
            continue
        along, depth = _rotated_size(item.pose.width_mm, item.pose.depth_mm, rotation)
        if direction in {"north", "south"}:
            wall_center_y = min_y + depth / 2 if direction == "north" else max_y - depth / 2
            start = min_x + along / 2
            end = max_x - along / 2
            for wall_center_x in _step_positions(
                start,
                end,
                options.wall_step_mm,
                options.snap_mm,
            ):
                add(
                    (wall_center_x, _snap(wall_center_y, options.snap_mm)),
                    rotation,
                    "wall",
                    direction,
                )
        else:
            vertical_center_x = min_x + depth / 2 if direction == "west" else max_x - depth / 2
            start = min_y + along / 2
            end = max_y - along / 2
            for vertical_center_y in _step_positions(
                start,
                end,
                options.wall_step_mm,
                options.snap_mm,
            ):
                add(
                    (_snap(vertical_center_x, options.snap_mm), vertical_center_y),
                    rotation,
                    "wall",
                    direction,
                )

    for rotation in rotations:
        width, depth = _rotated_size(item.pose.width_mm, item.pose.depth_mm, rotation)
        xs = {_snap(min_x + width / 2, options.snap_mm), _snap(max_x - width / 2, options.snap_mm)}
        ys = {
            _snap(min_y + depth / 2, options.snap_mm),
            _snap(max_y - depth / 2, options.snap_mm),
        }
        for x in sorted(xs):
            for y in sorted(ys):
                add((x, y), rotation, "corner", "room_corner")

    center = (
        _snap((min_x + max_x) / 2, options.snap_mm),
        _snap((min_y + max_y) / 2, options.snap_mm),
    )
    for rotation in rotations:
        add(center, rotation, "center", "room_center")

    for rotation in rotations:
        width, depth = _rotated_size(item.pose.width_mm, item.pose.depth_mm, rotation)
        grid_xs = _step_positions(
            min_x + width / 2,
            max_x - width / 2,
            options.grid_step_mm,
            options.snap_mm,
        )
        grid_ys = _step_positions(
            min_y + depth / 2,
            max_y - depth / 2,
            options.grid_step_mm,
            options.snap_mm,
        )
        for grid_x in grid_xs:
            for grid_y in grid_ys:
                add((grid_x, grid_y), rotation, "grid", "grid")

    return anchors


def _preflight(
    item: Furniture,
    catalog_item: CatalogItem | None,
    target_room: Room,
    options: CandidateOptions,
    rejections: _RejectionLog,
) -> bool:
    if catalog_item is None:
        rejections.add(
            item,
            target_room,
            item.pose,
            "original",
            "current",
            "CATALOG_ITEM_MISSING",
            "El mueble referencia un artículo de catálogo inexistente.",
        )
        return False
    if item.height_mm > target_room.ceiling_height_mm:
        rejections.add(
            item,
            target_room,
            item.pose,
            "original",
            "current",
            "FURNITURE_TOO_TALL",
            "El mueble supera la altura del techo de la habitación destino.",
            item.height_mm,
            target_room.ceiling_height_mm,
            "mm",
        )
        return False
    if options.preserve_room_function and target_room.type not in catalog_item.room_types:
        rejections.add(
            item,
            target_room,
            item.pose,
            "original",
            "current",
            "ROOM_TYPE_INCOMPATIBLE",
            "El mueble no es compatible con el tipo de la habitación destino.",
        )
        return False
    return True


def _hard_rejection(
    item: Furniture,
    target_room: Room,
    pose: Pose,
    anchor: CandidateAnchor,
    anchor_id: str | None,
    prepared: _PreparedRoom,
    obstacles: Sequence[FixedObstacle],
    options: CandidateOptions,
    rejections: _RejectionLog,
) -> bool:
    footprint = _footprint(pose)
    tolerance = options.geometry_config
    if not prepared.polygon.buffer(tolerance.wall_tolerance_mm).covers(footprint):
        outside_area = footprint.difference(prepared.polygon).area
        rejections.add(
            item,
            target_room,
            pose,
            anchor,
            anchor_id,
            "OUT_OF_ROOM",
            "El mueble no está contenido en la habitación destino.",
            outside_area,
            float(tolerance.wall_tolerance_mm),
            "mm2",
        )
        return True

    for obstacle in obstacles:
        if not footprint.intersects(obstacle.polygon):
            continue
        overlap = footprint.intersection(obstacle.polygon).area
        if overlap > tolerance.overlap_tolerance_mm2:
            rejections.add(
                item,
                target_room,
                pose,
                anchor,
                anchor_id,
                "OBSTACLE_COLLISION",
                "El mueble choca con un obstáculo fijo o un mueble bloqueado.",
                overlap,
                tolerance.overlap_tolerance_mm2,
                "mm2",
            )
            return True

    for door_zone in prepared.door_zones:
        overlap = footprint.intersection(door_zone).area
        if overlap > tolerance.overlap_tolerance_mm2:
            rejections.add(
                item,
                target_room,
                pose,
                anchor,
                anchor_id,
                "DOOR_BLOCKED",
                "El mueble invade la zona de acceso de una puerta.",
                overlap,
                tolerance.overlap_tolerance_mm2,
                "mm2",
            )
            return True
    return False


def _quality(
    item: Furniture,
    catalog_item: CatalogItem,
    pose: Pose,
    footprint: Polygon,
    anchor: CandidateAnchor,
    prepared: _PreparedRoom,
    obstacles: Sequence[FixedObstacle],
    options: CandidateOptions,
) -> tuple[list[str], LocalCandidateScores]:
    codes: list[str] = []
    config = options.geometry_config

    if catalog_item.wall_affinity != "none":
        distance = footprint.distance(prepared.polygon.boundary)
        if distance > config.wall_tolerance_mm:
            codes.append("WALL_AFFINITY")

    clearance = effective_clearance(item, catalog_item)
    clearance_blocked = False
    for zone in clearance_zones(item, clearance).values():
        for obstacle in obstacles:
            if zone.intersects(obstacle.polygon):
                overlap = zone.intersection(obstacle.polygon).area
                if overlap > config.overlap_tolerance_mm2:
                    clearance_blocked = True
                    break
        if clearance_blocked:
            break
    if clearance_blocked:
        codes.append("CLEARANCE_BLOCKED")

    for window in prepared.window_zones:
        if item.height_mm <= window.sill_mm:
            continue
        overlap = footprint.intersection(window.zone).area
        if overlap > config.overlap_tolerance_mm2:
            codes.append("WINDOW_BLOCKED")
            break

    door_distance = min(
        (footprint.distance(zone) for zone in prepared.door_zones),
        default=0.0,
    )
    return sorted(set(codes)), local_candidate_scores(
        anchor,
        codes,
        door_distance,
    )


def _selection_key(candidate: _ValidatedCandidate) -> tuple[int, int, int, int, int, str]:
    item = candidate.candidate
    return (
        _ANCHOR_PRIORITY[item.anchor],
        -item.quality_score,
        item.pose.rotation_deg,
        item.pose.center_mm[1],
        item.pose.center_mm[0],
        item.id,
    )


def _balanced_order(
    candidates: list[_ValidatedCandidate],
) -> list[_ValidatedCandidate]:
    by_room: dict[str, list[_ValidatedCandidate]] = {}
    for candidate in candidates:
        by_room.setdefault(candidate.candidate.room_id, []).append(candidate)
    ordered_rooms = {
        room_id: sorted(
            room_candidates,
            key=lambda candidate: (
                -candidate.candidate.quality_score,
                candidate.candidate.id,
            ),
        )
        for room_id, room_candidates in by_room.items()
    }
    ordered: list[_ValidatedCandidate] = []
    index = 0
    while True:
        added = False
        for room_id in sorted(ordered_rooms):
            room_candidates = ordered_rooms[room_id]
            if index >= len(room_candidates):
                continue
            ordered.append(room_candidates[index])
            added = True
        if not added:
            break
        index += 1
    return ordered


def _prune_room(
    candidates: list[_ValidatedCandidate],
    limit: int,
    spatial_cell_mm: int,
) -> list[_ValidatedCandidate]:
    if len(candidates) <= limit:
        return sorted(candidates, key=lambda candidate: candidate.candidate.id)

    ordered = sorted(candidates, key=_selection_key)
    selected: list[_ValidatedCandidate] = []
    selected_ids: set[str] = set()
    occupied_cells: set[tuple[int, int]] = set()
    for candidate in ordered:
        if len(selected) >= limit:
            break
        center = candidate.candidate.pose.center_mm
        cell = (center[0] // spatial_cell_mm, center[1] // spatial_cell_mm)
        if cell in occupied_cells:
            continue
        occupied_cells.add(cell)
        selected.append(candidate)
        selected_ids.add(candidate.candidate.id)

    for candidate in ordered:
        if len(selected) >= limit:
            break
        if candidate.candidate.id in selected_ids:
            continue
        selected.append(candidate)
        selected_ids.add(candidate.candidate.id)

    return sorted(selected, key=lambda candidate: candidate.candidate.id)


def _prune_item(
    candidates: list[_ValidatedCandidate],
    limit: int,
    spatial_cell_mm: int,
) -> list[_ValidatedCandidate]:
    room_ids = sorted({candidate.candidate.room_id for candidate in candidates})
    if len(candidates) <= limit or len(room_ids) <= 1:
        return _prune_room(candidates, limit, spatial_cell_mm)

    base_quota, remainder = divmod(limit, len(room_ids))
    selected: list[_ValidatedCandidate] = []
    for index, room_id in enumerate(room_ids):
        quota = base_quota + (1 if index < remainder else 0)
        room_candidates = [
            candidate for candidate in candidates if candidate.candidate.room_id == room_id
        ]
        selected.extend(_prune_room(room_candidates, quota, spatial_cell_mm))

    selected_ids = {candidate.candidate.id for candidate in selected}
    if len(selected) < limit:
        remaining = [
            candidate
            for candidate in _balanced_order(candidates)
            if candidate.candidate.id not in selected_ids
        ]
        selected.extend(remaining[: limit - len(selected)])

    return sorted(selected, key=lambda candidate: candidate.candidate.id)


def _prune_total(
    candidates_by_item: dict[str, list[_ValidatedCandidate]],
    limit: int,
) -> dict[str, list[_ValidatedCandidate]]:
    total = sum(len(candidates) for candidates in candidates_by_item.values())
    if total <= limit:
        return candidates_by_item

    ordered_items = sorted(candidates_by_item)
    ordered_candidates = {
        item_id: _balanced_order(candidates) for item_id, candidates in candidates_by_item.items()
    }
    selected: dict[str, list[_ValidatedCandidate]] = {item_id: [] for item_id in ordered_items}
    index = 0
    while sum(len(candidates) for candidates in selected.values()) < limit:
        added = False
        for item_id in ordered_items:
            candidates = ordered_candidates[item_id]
            if index >= len(candidates):
                continue
            selected[item_id].append(candidates[index])
            added = True
            if sum(len(candidates) for candidates in selected.values()) >= limit:
                break
        if not added:
            break
        index += 1

    return {
        item_id: sorted(candidates, key=lambda candidate: candidate.candidate.id)
        for item_id, candidates in selected.items()
    }


def build_conflict_graph(
    candidates: Sequence[Candidate],
    max_pairs: int = 2_000_000,
    overlap_tolerance_mm2: float = 1.0,
) -> tuple[list[CandidateConflict], bool]:
    by_room: dict[str, list[_ValidatedCandidate]] = {}
    for candidate in sorted(candidates, key=lambda entry: entry.id):
        by_room.setdefault(candidate.room_id, []).append(
            _ValidatedCandidate(candidate=candidate, footprint=candidate_footprint(candidate))
        )

    conflicts: list[CandidateConflict] = []
    for room_id in sorted(by_room):
        room_candidates = by_room[room_id]
        for first_index, first in enumerate(room_candidates):
            first_footprint = first.footprint
            for second in room_candidates[first_index + 1 :]:
                if first.candidate.furniture_id == second.candidate.furniture_id:
                    continue
                if not first_footprint.intersects(second.footprint):
                    continue
                overlap = first_footprint.intersection(second.footprint).area
                if overlap <= overlap_tolerance_mm2:
                    continue
                if len(conflicts) >= max_pairs:
                    return conflicts, False
                first_id, second_id = sorted([first.candidate.id, second.candidate.id])
                conflicts.append(
                    CandidateConflict(
                        first_candidate_id=first_id,
                        second_candidate_id=second_id,
                        first_furniture_id=first.candidate.furniture_id
                        if first_id == first.candidate.id
                        else second.candidate.furniture_id,
                        second_furniture_id=second.candidate.furniture_id
                        if second_id == second.candidate.id
                        else first.candidate.furniture_id,
                        room_id=room_id,
                        overlap_mm2=round(overlap, 3),
                    )
                )
    return conflicts, True


def _diagnostic(
    code: str,
    severity: DiagnosticSeverity,
    message: str,
    furniture_id: str | None = None,
    room_id: str | None = None,
    measured: float | None = None,
    limit: float | None = None,
    unit: str | None = None,
) -> CandidateDiagnostic:
    return CandidateDiagnostic(
        code=code,
        severity=severity,
        message=message,
        furniture_id=furniture_id,
        room_id=room_id,
        measured=measured,
        limit=limit,
        unit=unit,
    )


def _empty_result(
    plan: PlanDocument,
    options: CandidateOptions,
    diagnostics: list[CandidateDiagnostic],
) -> CandidateSet:
    return CandidateSet(
        plan_id=plan.id,
        structure_hash=structure_hash(plan),
        mode=options.mode,
        room_ids=list(options.room_ids),
        options=options,
        candidates=[],
        candidates_by_furniture={},
        conflicts=[],
        rejected=[],
        rejection_counts={},
        quality_counts={},
        diagnostics=diagnostics,
        stats=CandidateStats(
            plan_rooms=len(plan.rooms),
            plan_furniture=len(plan.furniture),
            selected_rooms=0,
            selected_items=0,
            locked_items=0,
            items_with_candidates=0,
            candidate_count=0,
            conflict_count=0,
            rejected_count=0,
            pruned_count=0,
        ),
        graph_complete=True,
        ready_for_solver=False,
    )


def generate_candidates(
    plan: PlanDocument,
    catalog: Catalog,
    options: CandidateOptions,
    obstacles: Sequence[FixedObstacle] = (),
) -> CandidateSet:
    limits = options.limits
    rooms_by_id = {room.id: room for room in plan.rooms}
    missing_rooms = [room_id for room_id in options.room_ids if room_id not in rooms_by_id]
    if missing_rooms:
        return _empty_result(
            plan,
            options,
            [
                _diagnostic(
                    "ROOM_NOT_FOUND",
                    "hard",
                    "Una de las habitaciones seleccionadas no existe en el plano.",
                    room_id=missing_rooms[0],
                )
            ],
        )
    if len(plan.rooms) > limits.max_rooms:
        return _empty_result(
            plan,
            options,
            [
                _diagnostic(
                    "SCOPE_EXCEEDED",
                    "hard",
                    "El plano supera el máximo de habitaciones permitido.",
                    measured=float(len(plan.rooms)),
                    limit=float(limits.max_rooms),
                    unit="rooms",
                )
            ],
        )
    if len(plan.furniture) > limits.max_items:
        return _empty_result(
            plan,
            options,
            [
                _diagnostic(
                    "SCOPE_EXCEEDED",
                    "hard",
                    "El plano supera el máximo de muebles permitido.",
                    measured=float(len(plan.furniture)),
                    limit=float(limits.max_items),
                    unit="items",
                )
            ],
        )

    selected_rooms = [rooms_by_id[room_id] for room_id in options.room_ids]
    selected_room_ids = set(options.room_ids)
    selected_items = sorted(
        [item for item in plan.furniture if not item.locked and item.room_id in selected_room_ids],
        key=lambda item: item.id,
    )
    locked_items = [
        item for item in plan.furniture if item.locked and item.room_id in selected_room_ids
    ]
    diagnostics: list[CandidateDiagnostic] = []
    if len(selected_items) > limits.max_items:
        return _empty_result(
            plan,
            options,
            [
                _diagnostic(
                    "SCOPE_EXCEEDED",
                    "hard",
                    "El alcance seleccionado supera el máximo de muebles móviles.",
                    measured=float(len(selected_items)),
                    limit=float(limits.max_items),
                    unit="items",
                )
            ],
        )
    if not selected_items:
        diagnostics.append(
            _diagnostic(
                "NO_ITEMS_IN_SCOPE",
                "quality",
                "Las habitaciones seleccionadas no contienen muebles móviles.",
            )
        )

    catalog_by_code = {item.code: item for item in catalog.items}
    prepared_rooms = {room.id: _prepare_room(plan, room, options) for room in selected_rooms}
    fixed_obstacles = list(obstacles)
    for item in plan.furniture:
        if item.locked:
            fixed_obstacles.append(FixedObstacle(id=item.id, polygon=furniture_footprint(item)))

    rejections = _RejectionLog(limits.max_rejections_per_item)
    valid_by_item: dict[str, list[_ValidatedCandidate]] = {}
    pruned_count = 0
    for item in selected_items:
        catalog_item = catalog_by_code.get(item.catalog_id)
        target_rooms = (
            [room for room in selected_rooms if room.id != item.room_id]
            if options.mode == "swap"
            else [rooms_by_id[item.room_id]]
        )
        item_candidates: list[_ValidatedCandidate] = []
        for target_room in target_rooms:
            if not _preflight(item, catalog_item, target_room, options, rejections):
                continue
            if catalog_item is None:
                continue
            prepared = prepared_rooms[target_room.id]
            for pose, anchor, anchor_id in _anchor_poses(
                item,
                rooms_by_id[item.room_id],
                target_room,
                prepared,
                options,
            ):
                if _hard_rejection(
                    item,
                    target_room,
                    pose,
                    anchor,
                    anchor_id,
                    prepared,
                    fixed_obstacles,
                    options,
                    rejections,
                ):
                    continue
                footprint = _footprint(pose)
                quality_codes, local_scores = _quality(
                    item,
                    catalog_item,
                    pose,
                    footprint,
                    anchor,
                    prepared,
                    fixed_obstacles,
                    options,
                )
                item_candidates.append(
                    _ValidatedCandidate(
                        candidate=Candidate(
                            id=_candidate_id(item.id, target_room.id, pose),
                            furniture_id=item.id,
                            catalog_id=item.catalog_id,
                            source_room_id=item.room_id,
                            room_id=target_room.id,
                            label=item.label,
                            pose=pose,
                            height_mm=item.height_mm,
                            anchor=anchor,
                            anchor_id=anchor_id,
                            quality_codes=quality_codes,
                            quality_score=local_scores.quality_score,
                            circulation_score=local_scores.circulation,
                            free_space_score=local_scores.free_space,
                            functionality_score=local_scores.functionality,
                            visual_balance_score=local_scores.visual_balance,
                            objective_score=local_scores.objective_score,
                        ),
                        footprint=footprint,
                    )
                )

        kept_for_item = _prune_item(
            item_candidates,
            limits.max_candidates_per_item,
            _SPATIAL_CELL_MM,
        )
        pruned_count += len(item_candidates) - len(kept_for_item)
        valid_by_item[item.id] = kept_for_item

    valid_total = sum(len(candidates) for candidates in valid_by_item.values())
    valid_by_item = _prune_total(valid_by_item, limits.max_total_candidates)
    kept_total = sum(len(candidates) for candidates in valid_by_item.values())
    pruned_count += valid_total - kept_total

    for item in selected_items:
        if valid_by_item.get(item.id):
            continue
        diagnostics.append(
            _diagnostic(
                "ITEM_NO_CANDIDATES",
                "hard",
                (
                    "El mueble no tiene ninguna posición válida en la habitación "
                    "destino del intercambio."
                    if options.mode == "swap"
                    else "El mueble no tiene ninguna posición válida."
                ),
                furniture_id=item.id,
                room_id=item.room_id,
            )
        )

    kept_candidates = sorted(
        [candidate.candidate for candidates in valid_by_item.values() for candidate in candidates],
        key=lambda candidate: candidate.id,
    )
    conflicts, graph_complete = build_conflict_graph(
        kept_candidates,
        max_pairs=limits.max_conflict_pairs,
        overlap_tolerance_mm2=options.geometry_config.overlap_tolerance_mm2,
    )
    if not graph_complete:
        diagnostics.append(
            _diagnostic(
                "CONFLICT_LIMIT_EXCEEDED",
                "hard",
                "El grafo de conflictos superó el límite y quedó truncado.",
                measured=float(len(conflicts)),
                limit=float(limits.max_conflict_pairs),
                unit="pairs",
            )
        )

    candidates_by_furniture = {
        item.id: [candidate.candidate.id for candidate in valid_by_item.get(item.id, [])]
        for item in selected_items
    }
    quality_counts: Counter[str] = Counter()
    for candidate in kept_candidates:
        quality_counts.update(candidate.quality_codes)
    hard_failure = any(diagnostic.severity == "hard" for diagnostic in diagnostics)
    ready_for_solver = not hard_failure and graph_complete

    return CandidateSet(
        plan_id=plan.id,
        structure_hash=structure_hash(plan),
        mode=options.mode,
        room_ids=list(options.room_ids),
        options=options,
        candidates=kept_candidates,
        candidates_by_furniture=candidates_by_furniture,
        conflicts=conflicts,
        rejected=rejections.entries,
        rejection_counts=dict(sorted(rejections.counts.items())),
        quality_counts=dict(sorted(quality_counts.items())),
        diagnostics=diagnostics,
        stats=CandidateStats(
            plan_rooms=len(plan.rooms),
            plan_furniture=len(plan.furniture),
            selected_rooms=len(selected_rooms),
            selected_items=len(selected_items),
            locked_items=len(locked_items),
            items_with_candidates=sum(
                1 for candidates in candidates_by_furniture.values() if candidates
            ),
            candidate_count=len(kept_candidates),
            conflict_count=len(conflicts),
            rejected_count=rejections.total,
            pruned_count=pruned_count,
        ),
        graph_complete=graph_complete,
        ready_for_solver=ready_for_solver,
    )
