import math
from collections import deque
from dataclasses import dataclass

from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from spacemind_geometry.models import GeometryConfig
from spacemind_geometry.shapes import cell_box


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


def _neighbors(row: int, col: int, rows: int, cols: int) -> list[tuple[int, int]]:
    result: list[tuple[int, int]] = []
    if row > 0:
        result.append((row - 1, col))
    if row + 1 < rows:
        result.append((row + 1, col))
    if col > 0:
        result.append((row, col - 1))
    if col + 1 < cols:
        result.append((row, col + 1))
    return result


def _connected_cells(
    passable: list[list[bool]],
    target: tuple[int, int],
    rows: int,
    cols: int,
) -> set[tuple[int, int]]:
    if not passable[target[0]][target[1]]:
        return set()
    visited = {target}
    queue = deque([target])
    while queue:
        row, col = queue.popleft()
        for next_row, next_col in _neighbors(row, col, rows, cols):
            next_cell = (next_row, next_col)
            if passable[next_row][next_col] and next_cell not in visited:
                visited.add(next_cell)
                queue.append(next_cell)
    return visited


def _nearest_cell(
    candidates: set[tuple[int, int]],
    anchor: Point,
    x0: float,
    y0: float,
    resolution: int,
) -> tuple[int, int] | None:
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda cell: (
            (x0 + (cell[1] + 0.5) * resolution - anchor.x) ** 2
            + (y0 + (cell[0] + 0.5) * resolution - anchor.y) ** 2,
            cell[0],
            cell[1],
        ),
    )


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

    inside = [[False for _ in range(cols)] for _ in range(rows)]
    blocked = [[False for _ in range(cols)] for _ in range(rows)]
    for row in range(rows):
        for col in range(cols):
            cell = cell_box(
                x0 + col * resolution,
                y0 + row * resolution,
                resolution,
            )
            covered = room.covers(cell)
            inside[row][col] = covered
            blocked[row][col] = not covered

    for obstacle in obstacles:
        if not room.intersects(obstacle):
            continue
        obstacle_minx, obstacle_miny, obstacle_maxx, obstacle_maxy = obstacle.bounds
        start_col = max(0, math.floor((obstacle_minx - x0) / resolution) - 1)
        end_col = min(
            cols - 1,
            math.ceil((obstacle_maxx - x0) / resolution) + 1,
        )
        start_row = max(0, math.floor((obstacle_miny - y0) / resolution) - 1)
        end_row = min(
            rows - 1,
            math.ceil((obstacle_maxy - y0) / resolution) + 1,
        )
        for row in range(start_row, end_row + 1):
            for col in range(start_col, end_col + 1):
                if not inside[row][col]:
                    continue
                cell = cell_box(
                    x0 + col * resolution,
                    y0 + row * resolution,
                    resolution,
                )
                if obstacle.intersection(cell).area > 0:
                    blocked[row][col] = True

    distance = [[-1 for _ in range(cols)] for _ in range(rows)]
    queue: deque[tuple[int, int]] = deque()
    for row in range(rows):
        for col in range(cols):
            if blocked[row][col]:
                distance[row][col] = 0
                queue.append((row, col))
    while queue:
        row, col = queue.popleft()
        for next_row, next_col in _neighbors(row, col, rows, cols):
            if distance[next_row][next_col] == -1:
                distance[next_row][next_col] = distance[row][col] + 1
                queue.append((next_row, next_col))

    free = [
        [inside[row][col] and not blocked[row][col] for col in range(cols)] for row in range(rows)
    ]
    passable = [
        [free[row][col] and distance[row][col] >= radius_cells for col in range(cols)]
        for row in range(rows)
    ]

    free_cells = {(row, col) for row in range(rows) for col in range(cols) if free[row][col]}
    passable_cells = {
        (row, col) for row in range(rows) for col in range(cols) if passable[row][col]
    }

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
        sources = {
            (row, col)
            for row, col in free_cells
            if zone.covers(
                Point(
                    x0 + (col + 0.5) * resolution,
                    y0 + (row + 0.5) * resolution,
                )
            )
        }
        door_sources.append(sources)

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

    passable_area = len(passable_cells) * resolution * resolution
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
