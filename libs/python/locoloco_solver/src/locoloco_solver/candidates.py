import hashlib
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

from locoloco_domain.canonical import structure_hash
from locoloco_domain.catalog import Catalog, CatalogItem
from locoloco_domain.plan import Furniture, PlanDocument, Pose, Room, RotationDeg
from locoloco_geometry.models import FixedObstacle
from locoloco_geometry.shapes import (
    door_swing_zone,
    furniture_footprint,
    opening_access_zone,
    room_polygon,
    use_space_sharing_compatible,
    use_space_zones,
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
    buffered_polygon: Polygon
    access_zones: tuple[BaseGeometry, ...]
    swing_zones: tuple[BaseGeometry, ...]
    window_zones: tuple[_WindowAccess, ...]


@dataclass(frozen=True)
class _FixedUseSpace:
    item: Furniture
    footprint: Polygon
    zones: dict[str, Polygon]
    catalog_item: CatalogItem | None


@dataclass(frozen=True)
class _ValidatedCandidate:
    candidate: Candidate
    item: Furniture
    footprint: Polygon
    use_zones: dict[str, Polygon]
    catalog_item: CatalogItem | None
    bounds: tuple[float, float, float, float]
    use_bounds: tuple[float, float, float, float] | None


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


def _bounds_overlap(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> bool:
    return (
        first[0] <= second[2]
        and second[0] <= first[2]
        and first[1] <= second[3]
        and second[1] <= first[3]
    )


def _geometry_bounds(geometry: BaseGeometry) -> tuple[float, float, float, float]:
    minx, miny, maxx, maxy = geometry.bounds
    return (minx, miny, maxx, maxy)


def _union_bounds(
    geometries: Sequence[BaseGeometry],
) -> tuple[float, float, float, float] | None:
    if not geometries:
        return None
    minx = min(geometry.bounds[0] for geometry in geometries)
    miny = min(geometry.bounds[1] for geometry in geometries)
    maxx = max(geometry.bounds[2] for geometry in geometries)
    maxy = max(geometry.bounds[3] for geometry in geometries)
    return (minx, miny, maxx, maxy)


def _combined_bounds(
    entry: _ValidatedCandidate,
) -> tuple[float, float, float, float]:
    if entry.use_bounds is None:
        return entry.bounds
    footprint = entry.bounds
    use = entry.use_bounds
    return (
        min(footprint[0], use[0]),
        min(footprint[1], use[1]),
        max(footprint[2], use[2]),
        max(footprint[3], use[3]),
    )


def _clipped_use_zones(
    item: Furniture,
    catalog_item: CatalogItem | None,
    room_polygon_value: Polygon,
    tolerance_mm2: float,
) -> dict[str, Polygon]:
    zones: dict[str, Polygon] = {}
    for direction, zone in use_space_zones(item, catalog_item).items():
        clipped = zone.intersection(room_polygon_value)
        if clipped.area > tolerance_mm2:
            zones[direction] = cast(Polygon, clipped)
    return zones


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
    access_zones: list[BaseGeometry] = []
    swing_zones: list[BaseGeometry] = []
    window_zones: list[_WindowAccess] = []
    for wall in plan.walls:
        for opening in wall.openings:
            if opening.kind in {"door", "passage"}:
                zone = opening_access_zone(wall, opening, room, options.geometry_config)
                if zone is not None:
                    clipped = zone.intersection(polygon)
                    if clipped.area > 0:
                        access_zones.append(clipped)
                swing = door_swing_zone(wall, opening, room, options.geometry_config)
                if swing is not None:
                    clipped_swing = swing.intersection(polygon)
                    if clipped_swing.area > 0:
                        swing_zones.append(clipped_swing)
            elif opening.kind == "window" and opening.sill_mm is not None:
                zone = window_access_zone(wall, opening, room, options.geometry_config)
                if zone is not None:
                    clipped = zone.intersection(polygon)
                    if clipped.area > 0:
                        window_zones.append(_WindowAccess(zone=clipped, sill_mm=opening.sill_mm))
    return _PreparedRoom(
        room=room,
        polygon=polygon,
        buffered_polygon=polygon.buffer(options.geometry_config.wall_tolerance_mm),
        access_zones=tuple(access_zones),
        swing_zones=tuple(swing_zones),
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
    catalog_item: CatalogItem | None,
    target_room: Room,
    pose: Pose,
    anchor: CandidateAnchor,
    anchor_id: str | None,
    prepared: _PreparedRoom,
    obstacles: Sequence[FixedObstacle],
    fixed_use_spaces: Sequence[_FixedUseSpace],
    options: CandidateOptions,
    rejections: _RejectionLog,
) -> tuple[bool, Polygon, dict[str, Polygon], dict[str, Polygon]]:
    footprint = _footprint(pose)
    footprint_bounds = _geometry_bounds(footprint)
    tolerance = options.geometry_config
    if not prepared.buffered_polygon.covers(footprint):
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
        return True, footprint, {}, {}

    candidate_item = item.model_copy(update={"pose": pose}, deep=False)
    raw_use_zones = use_space_zones(candidate_item, catalog_item)
    use_zones: dict[str, Polygon] = {}
    for direction, zone in raw_use_zones.items():
        if not _bounds_overlap(_geometry_bounds(zone), _geometry_bounds(prepared.polygon)):
            continue
        clipped = zone.intersection(prepared.polygon)
        if clipped.area > tolerance.overlap_tolerance_mm2:
            use_zones[direction] = cast(Polygon, clipped)

    for obstacle in obstacles:
        if not _bounds_overlap(footprint_bounds, _geometry_bounds(obstacle.polygon)):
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
            return True, footprint, raw_use_zones, use_zones

    fixed_use_ids = {fixed.item.id for fixed in fixed_use_spaces}
    for zone in use_zones.values():
        zone_bounds = _geometry_bounds(zone)
        for obstacle in obstacles:
            if obstacle.id in fixed_use_ids:
                continue
            if not _bounds_overlap(zone_bounds, _geometry_bounds(obstacle.polygon)):
                continue
            overlap = zone.intersection(obstacle.polygon).area
            if overlap > tolerance.overlap_tolerance_mm2:
                rejections.add(
                    item,
                    target_room,
                    pose,
                    anchor,
                    anchor_id,
                    "USE_SPACE_BLOCKED",
                    "El espacio de uso del mueble choca con un obstáculo fijo.",
                    overlap,
                    tolerance.overlap_tolerance_mm2,
                    "mm2",
                )
                return True, footprint, raw_use_zones, use_zones

    for fixed in fixed_use_spaces:
        if fixed.item.id == item.id:
            continue
        fixed_bounds = _geometry_bounds(fixed.footprint)
        footprint_hits = any(
            _bounds_overlap(footprint_bounds, _geometry_bounds(zone))
            and footprint.intersection(zone).area > tolerance.overlap_tolerance_mm2
            for zone in fixed.zones.values()
        )
        fixed_hits = any(
            _bounds_overlap(fixed_bounds, _geometry_bounds(zone))
            and fixed.footprint.intersection(zone).area > tolerance.overlap_tolerance_mm2
            for zone in use_zones.values()
        )
        zone_hits = any(
            _bounds_overlap(_geometry_bounds(zone), _geometry_bounds(fixed_zone))
            and zone.intersection(fixed_zone).area > tolerance.overlap_tolerance_mm2
            for zone in use_zones.values()
            for fixed_zone in fixed.zones.values()
        )
        if not (footprint_hits or fixed_hits or zone_hits):
            continue
        if use_space_sharing_compatible(
            candidate_item,
            footprint,
            use_zones,
            catalog_item,
            fixed.item,
            fixed.footprint,
            fixed.zones,
            fixed.catalog_item,
            tolerance.overlap_tolerance_mm2,
        ):
            continue
        code = "USE_SPACE_OVERLAP" if zone_hits else "USE_SPACE_BLOCKED"
        message = (
            "El espacio de uso del mueble se solapa con el de un bloqueado."
            if zone_hits
            else (
                "El mueble ocupa el espacio de uso de un mueble bloqueado."
                if footprint_hits
                else "El mueble bloqueado ocupa el espacio de uso del mueble."
            )
        )
        rejections.add(
            item,
            target_room,
            pose,
            anchor,
            anchor_id,
            code,
            message,
        )
        return True, footprint, raw_use_zones, use_zones

    for access_zone in prepared.access_zones:
        if not _bounds_overlap(footprint_bounds, _geometry_bounds(access_zone)):
            continue
        overlap = footprint.intersection(access_zone).area
        if overlap > tolerance.overlap_tolerance_mm2:
            rejections.add(
                item,
                target_room,
                pose,
                anchor,
                anchor_id,
                "OPENING_BLOCKED",
                "El mueble invade una puerta o un paso accesible.",
                overlap,
                tolerance.overlap_tolerance_mm2,
                "mm2",
            )
            return True, footprint, raw_use_zones, use_zones

    for swing_zone in prepared.swing_zones:
        if not _bounds_overlap(footprint_bounds, _geometry_bounds(swing_zone)):
            continue
        overlap = footprint.intersection(swing_zone).area
        if overlap > tolerance.overlap_tolerance_mm2:
            rejections.add(
                item,
                target_room,
                pose,
                anchor,
                anchor_id,
                "DOOR_SWING_BLOCKED",
                "El mueble invade el barrido de la hoja de una puerta.",
                overlap,
                tolerance.overlap_tolerance_mm2,
                "mm2",
            )
            return True, footprint, raw_use_zones, use_zones

    for window in prepared.window_zones:
        if item.height_mm <= window.sill_mm:
            continue
        if not _bounds_overlap(footprint_bounds, _geometry_bounds(window.zone)):
            continue
        overlap = footprint.intersection(window.zone).area
        if overlap > tolerance.overlap_tolerance_mm2:
            rejections.add(
                item,
                target_room,
                pose,
                anchor,
                anchor_id,
                "WINDOW_BLOCKED",
                "El mueble alto invade la zona de acceso de una ventana.",
                overlap,
                tolerance.overlap_tolerance_mm2,
                "mm2",
            )
            return True, footprint, raw_use_zones, use_zones
    return False, footprint, raw_use_zones, use_zones


def _quality(
    item: Furniture,
    catalog_item: CatalogItem,
    footprint: Polygon,
    anchor: CandidateAnchor,
    prepared: _PreparedRoom,
    obstacles: Sequence[FixedObstacle],
    options: CandidateOptions,
    use_zones: dict[str, Polygon],
) -> tuple[list[str], LocalCandidateScores]:
    codes: list[str] = []
    config = options.geometry_config

    if catalog_item.wall_affinity != "none":
        distance = footprint.distance(prepared.polygon.boundary)
        if distance > config.wall_tolerance_mm:
            codes.append("WALL_AFFINITY")

    clearance_blocked = False
    for zone in use_zones.values():
        zone_bounds = _geometry_bounds(zone)
        for obstacle in obstacles:
            if not _bounds_overlap(zone_bounds, _geometry_bounds(obstacle.polygon)):
                continue
            overlap = zone.intersection(obstacle.polygon).area
            if overlap > config.overlap_tolerance_mm2:
                clearance_blocked = True
                break
        if clearance_blocked:
            break
    if clearance_blocked:
        codes.append("CLEARANCE_BLOCKED")

    footprint_bounds = _geometry_bounds(footprint)
    for window in prepared.window_zones:
        if item.height_mm <= window.sill_mm:
            continue
        if not _bounds_overlap(footprint_bounds, _geometry_bounds(window.zone)):
            continue
        overlap = footprint.intersection(window.zone).area
        if overlap > config.overlap_tolerance_mm2:
            codes.append("WINDOW_BLOCKED")
            break

    door_distance = min(
        (footprint.distance(zone) for zone in prepared.access_zones),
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


def _validated_candidate(
    candidate: Candidate,
    catalog: Catalog | None,
    room_polygon_value: Polygon | None = None,
) -> _ValidatedCandidate:
    catalog_item = catalog.item_by_code(candidate.catalog_id) if catalog is not None else None
    footprint = candidate_footprint(candidate)
    item = Furniture(
        id=candidate.furniture_id,
        catalog_id=candidate.catalog_id,
        room_id=candidate.room_id,
        label=candidate.label,
        pose=candidate.pose,
        height_mm=candidate.height_mm,
    )
    use_zones: dict[str, Polygon] = {}
    if catalog_item is not None:
        use_zones = use_space_zones(item, catalog_item)
        if room_polygon_value is not None:
            use_zones = {
                direction: cast(Polygon, zone.intersection(room_polygon_value))
                for direction, zone in use_zones.items()
                if zone.intersection(room_polygon_value).area > 1.0
            }
    return _ValidatedCandidate(
        candidate=candidate,
        item=item,
        footprint=footprint,
        use_zones=use_zones,
        catalog_item=catalog_item,
        bounds=_geometry_bounds(footprint),
        use_bounds=_union_bounds(list(use_zones.values())),
    )


def _pair_has_use_space_conflict(
    first: _ValidatedCandidate,
    second: _ValidatedCandidate,
    tolerance_mm2: float,
) -> tuple[bool, float]:
    if not first.use_zones or not second.use_zones:
        return False, 0.0
    if use_space_sharing_compatible(
        first.item,
        first.footprint,
        first.use_zones,
        first.catalog_item,
        second.item,
        second.footprint,
        second.use_zones,
        second.catalog_item,
        tolerance_mm2,
    ):
        return False, 0.0

    overlaps: list[float] = []
    second_footprint_bounds = second.bounds
    first_footprint_bounds = first.bounds
    for zone in first.use_zones.values():
        zone_bounds = _geometry_bounds(zone)
        if _bounds_overlap(zone_bounds, second_footprint_bounds):
            overlaps.append(zone.intersection(second.footprint).area)
        for other_zone in second.use_zones.values():
            if _bounds_overlap(zone_bounds, _geometry_bounds(other_zone)):
                overlaps.append(zone.intersection(other_zone).area)
    for zone in second.use_zones.values():
        if _bounds_overlap(_geometry_bounds(zone), first_footprint_bounds):
            overlaps.append(zone.intersection(first.footprint).area)
    significant = [value for value in overlaps if value > tolerance_mm2]
    return bool(significant), max(significant, default=0.0)


def build_conflict_graph(
    candidates: Sequence[Candidate],
    max_pairs: int = 2_000_000,
    overlap_tolerance_mm2: float = 1.0,
    catalog: Catalog | None = None,
    room_polygons: dict[str, Polygon] | None = None,
    validated: Sequence[_ValidatedCandidate] | None = None,
) -> tuple[list[CandidateConflict], bool]:
    """Build inter-furniture candidate conflicts.

    ``validated`` lets ``generate_candidates`` reuse the footprints and use
    zones it already computed. Without it this function keeps its public,
    self-contained behaviour.
    """

    by_room: dict[str, list[_ValidatedCandidate]] = {}
    prepared = (
        list(validated)
        if validated is not None
        else [
            _validated_candidate(
                candidate,
                catalog,
                None if room_polygons is None else room_polygons.get(candidate.room_id),
            )
            for candidate in sorted(candidates, key=lambda entry: entry.id)
        ]
    )
    for entry in prepared:
        by_room.setdefault(entry.candidate.room_id, []).append(entry)

    conflicts: list[CandidateConflict] = []
    for room_id in sorted(by_room):
        # Sweep on the x axis so pairs whose bounding boxes cannot touch are
        # never sent to Shapely. Rooms commonly have hundreds of candidates,
        # which makes the naive O(n²) loop the dominant cost.
        room_candidates = sorted(
            by_room[room_id],
            key=lambda entry: (
                _combined_bounds(entry)[0],
                _combined_bounds(entry)[1],
                entry.candidate.id,
            ),
        )
        for first_index, first in enumerate(room_candidates):
            first_bounds = first.bounds
            first_use_bounds = first.use_bounds
            first_combined = _combined_bounds(first)
            for second in room_candidates[first_index + 1 :]:
                if _combined_bounds(second)[0] > first_combined[2]:
                    break
                if first.candidate.furniture_id == second.candidate.furniture_id:
                    continue
                second_use_bounds = second.use_bounds
                use_bounds_possible = (
                    (
                        first_use_bounds is not None
                        and _bounds_overlap(first_use_bounds, second.bounds)
                    )
                    or (
                        second_use_bounds is not None
                        and _bounds_overlap(second_use_bounds, first_bounds)
                    )
                    or (
                        first_use_bounds is not None
                        and second_use_bounds is not None
                        and _bounds_overlap(first_use_bounds, second_use_bounds)
                    )
                )
                if not _bounds_overlap(first_bounds, second.bounds) and not use_bounds_possible:
                    continue
                footprint_overlap = 0.0
                if _bounds_overlap(first_bounds, second.bounds):
                    footprint_overlap = first.footprint.intersection(second.footprint).area
                use_conflict, use_overlap = _pair_has_use_space_conflict(
                    first,
                    second,
                    overlap_tolerance_mm2,
                )
                if footprint_overlap <= overlap_tolerance_mm2 and not use_conflict:
                    continue
                overlap = max(footprint_overlap, use_overlap)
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
                "hard",
                "Las habitaciones seleccionadas no contienen muebles móviles.",
            )
        )

    catalog_by_code = {item.code: item for item in catalog.items}
    prepared_rooms = {room.id: _prepare_room(plan, room, options) for room in selected_rooms}
    fixed_obstacles = list(obstacles)
    fixed_use_spaces: list[_FixedUseSpace] = []
    for item in plan.furniture:
        if item.locked:
            locked_footprint = furniture_footprint(item)
            fixed_obstacles.append(FixedObstacle(id=item.id, polygon=locked_footprint))
            locked_catalog = catalog_by_code.get(item.catalog_id)
            fixed_use_spaces.append(
                _FixedUseSpace(
                    item=item,
                    footprint=locked_footprint,
                    zones=_clipped_use_zones(
                        item,
                        locked_catalog,
                        room_polygon(rooms_by_id[item.room_id]),
                        options.geometry_config.overlap_tolerance_mm2,
                    ),
                    catalog_item=locked_catalog,
                )
            )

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
                rejected, footprint, raw_use_zones, _clipped_zones = _hard_rejection(
                    item,
                    catalog_item,
                    target_room,
                    pose,
                    anchor,
                    anchor_id,
                    prepared,
                    fixed_obstacles,
                    fixed_use_spaces,
                    options,
                    rejections,
                )
                if rejected:
                    continue
                quality_codes, local_scores = _quality(
                    item,
                    catalog_item,
                    footprint,
                    anchor,
                    prepared,
                    fixed_obstacles,
                    options,
                    raw_use_zones,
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
                        item=item,
                        footprint=footprint,
                        use_zones=_clipped_zones,
                        catalog_item=catalog_item,
                        bounds=_geometry_bounds(footprint),
                        use_bounds=_union_bounds(list(_clipped_zones.values())),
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

    kept_validated = [
        candidate for candidates in valid_by_item.values() for candidate in candidates
    ]
    kept_candidates = sorted(
        [candidate.candidate for candidate in kept_validated],
        key=lambda candidate: candidate.id,
    )
    # Reuse the validated candidates and their room-clipped use zones so the
    # conflict graph mirrors the validator instead of adding false conflicts
    # from zones that lie outside the room.
    conflicts, graph_complete = build_conflict_graph(
        kept_candidates,
        max_pairs=limits.max_conflict_pairs,
        overlap_tolerance_mm2=options.geometry_config.overlap_tolerance_mm2,
        catalog=catalog,
        validated=kept_validated,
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
