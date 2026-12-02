import math
from dataclasses import dataclass

import numpy as np
import shapely
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from locoloco_geometry.models import GeometryConfig


@dataclass(frozen=True)
class CirculationMetrics:
    free_connected: bool
    connected: bool
    min_aisle_ok: bool
    passable_area_mm2: int
    passable_ratio: float
    reachable_doors: int
    total_doors: int
    door_access_missing: bool


def _shift_or(mask: np.ndarray) -> np.ndarray:
    """Return the 4-neighbour dilation of a boolean grid."""

    expanded = np.zeros_like(mask)
    expanded[1:, :] |= mask[:-1, :]
    expanded[:-1, :] |= mask[1:, :]
    expanded[:, 1:] |= mask[:, :-1]
    expanded[:, :-1] |= mask[:, 1:]
    return expanded


def _distance_from_blocked(blocked: np.ndarray) -> np.ndarray:
    distance = np.full(blocked.shape, -1, dtype=np.int32)
    distance[blocked] = 0
    current = blocked.copy()
    level = 0
    while current.any():
        level += 1
        newly = _shift_or(current) & (distance < 0)
        if not newly.any():
            break
        distance[newly] = level
        current = newly
    return distance


def _connected_cells(
    passable: np.ndarray,
    target: tuple[int, int],
    rows: int,
    cols: int,
) -> set[tuple[int, int]]:
    del rows, cols
    if not passable[target[0], target[1]]:
        return set()
    visited = np.zeros_like(passable, dtype=bool)
    visited[target] = True
    current = visited.copy()
    while current.any():
        newly = _shift_or(current) & passable & ~visited
        if not newly.any():
            break
        visited |= newly
        current = newly
    return {(int(row), int(col)) for row, col in np.argwhere(visited).tolist()}


def _nearest_cell(
    candidates: np.ndarray,
    anchor: Point,
    x0: float,
    y0: float,
    resolution: int,
) -> tuple[int, int] | None:
    if candidates.size == 0:
        return None
    columns = candidates[:, 1]
    rows = candidates[:, 0]
    distances = (x0 + (columns + 0.5) * resolution - anchor.x) ** 2 + (
        y0 + (rows + 0.5) * resolution - anchor.y
    ) ** 2
    # Match the previous deterministic tie-break: nearest, then row, then col.
    order = np.lexsort((columns, rows, distances))
    selected = candidates[order[0]]
    return int(selected[0]), int(selected[1])


def _cell_boxes(
    x0: float,
    y0: float,
    rows: int,
    cols: int,
    resolution: int,
) -> np.ndarray:
    xs = x0 + np.arange(cols, dtype=float) * resolution
    ys = y0 + np.arange(rows, dtype=float) * resolution
    xmin, ymin = np.meshgrid(xs, ys)
    return shapely.box(xmin, ymin, xmin + resolution, ymin + resolution)


def _covered_cells(
    zone: BaseGeometry, cells: np.ndarray, x0: float, y0: float, resolution: int
) -> np.ndarray:
    if cells.size == 0:
        return np.zeros(0, dtype=bool)
    xs = x0 + (cells[:, 1] + 0.5) * resolution
    ys = y0 + (cells[:, 0] + 0.5) * resolution
    return np.asarray(shapely.covers(zone, shapely.points(xs, ys)), dtype=bool)


def evaluate_circulation(
    room: Polygon,
    obstacles: list[BaseGeometry],
    door_zones: list[BaseGeometry],
    config: GeometryConfig,
) -> CirculationMetrics:
    resolution = config.grid_resolution_mm
    minx, miny, maxx, maxy = room.bounds
    radius_cells = math.ceil((config.min_aisle_mm / 2) / resolution)
    border = radius_cells + 2
    x0 = minx - border * resolution
    y0 = miny - border * resolution
    cols = math.ceil((maxx - minx) / resolution) + 2 * border
    rows = math.ceil((maxy - miny) / resolution) + 2 * border

    # Vectorised grid construction: one Shapely call per room instead of one
    # Python/Shapely call per cell. This is the hot path under 0.1 CPU.
    boxes = _cell_boxes(x0, y0, rows, cols, resolution)
    inside = shapely.covers(room, boxes)
    blocked = ~inside

    for obstacle in obstacles:
        if not room.intersects(obstacle):
            continue
        obstacle_minx, obstacle_miny, obstacle_maxx, obstacle_maxy = obstacle.bounds
        start_col = max(0, math.floor((obstacle_minx - x0) / resolution) - 1)
        end_col = min(cols - 1, math.ceil((obstacle_maxx - x0) / resolution) + 1)
        start_row = max(0, math.floor((obstacle_miny - y0) / resolution) - 1)
        end_row = min(rows - 1, math.ceil((obstacle_maxy - y0) / resolution) + 1)
        window = boxes[start_row : end_row + 1, start_col : end_col + 1]
        hits = shapely.area(shapely.intersection(obstacle, window)) > 0
        blocked[start_row : end_row + 1, start_col : end_col + 1] |= hits

    distance = _distance_from_blocked(blocked)

    free = inside & ~blocked
    passable = free & (distance >= radius_cells)

    free_cells = np.argwhere(free)
    passable_cells = np.argwhere(passable)

    centroid = room.centroid
    free_target = _nearest_cell(free_cells, centroid, x0, y0, resolution)
    passable_target = _nearest_cell(passable_cells, centroid, x0, y0, resolution)
    free_component = (
        _connected_cells(free, free_target, rows, cols) if free_target is not None else set()
    )
    passable_component = (
        _connected_cells(passable, passable_target, rows, cols)
        if passable_target is not None
        else set()
    )

    door_sources: list[set[tuple[int, int]]] = []
    for zone in door_zones:
        covered = _covered_cells(zone, free_cells, x0, y0, resolution)
        door_sources.append({(int(row), int(col)) for row, col in free_cells[covered].tolist()})

    no_doors = len(door_zones) == 0
    reachable_doors = sum(
        1
        for sources in door_sources
        if sources and any(source in free_component for source in sources)
    )
    free_connected = bool(door_sources) and reachable_doors == len(door_sources)

    free_space = room.difference(unary_union(obstacles)) if obstacles else room
    eroded = free_space.buffer(-config.min_aisle_mm / 2)
    if eroded.is_empty or not door_zones:
        geometric_aisle_ok = False
    else:
        components = list(eroded.geoms) if isinstance(eroded, MultiPolygon) else [eroded]
        centroid = Point(room.centroid.x, room.centroid.y)
        target_component = min(components, key=lambda component: component.distance(centroid))
        geometric_aisle_ok = all(
            target_component.intersection(zone).area > 0 for zone in door_zones
        )

    min_aisle_sources_ok = (
        all(any(source in passable_component for source in sources) for sources in door_sources)
        if door_sources
        else False
    )
    connected = bool(door_sources) and min_aisle_sources_ok
    min_aisle_ok = connected and geometric_aisle_ok

    passable_area = int(np.count_nonzero(passable)) * resolution * resolution
    passable_ratio = passable_area / room.area if room.area > 0 else 0.0

    return CirculationMetrics(
        free_connected=free_connected,
        connected=connected,
        min_aisle_ok=min_aisle_ok,
        passable_area_mm2=passable_area,
        passable_ratio=round(passable_ratio, 6),
        reachable_doors=reachable_doors,
        total_doors=len(door_zones),
        door_access_missing=no_doors,
    )
