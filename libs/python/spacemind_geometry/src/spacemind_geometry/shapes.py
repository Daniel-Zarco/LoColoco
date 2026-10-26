import math

from shapely.geometry import Point, Polygon, box
from spacemind_domain.catalog import CatalogItem
from spacemind_domain.common import Clearance
from spacemind_domain.plan import Furniture, Opening, Room, Wall

from spacemind_geometry.models import GeometryConfig


def room_polygon(room: Room) -> Polygon:
    return Polygon(room.polygon_mm)


def _transform(
    center: tuple[float, float],
    rotation_deg: int,
    x: float,
    y: float,
) -> tuple[float, float]:
    radians = math.radians(rotation_deg)
    cos = math.cos(radians)
    sin = math.sin(radians)
    return (
        center[0] + x * cos - y * sin,
        center[1] + x * sin + y * cos,
    )


def furniture_footprint(furniture: Furniture) -> Polygon:
    half_width = furniture.pose.width_mm / 2
    half_depth = furniture.pose.depth_mm / 2
    center = (
        float(furniture.pose.center_mm[0]),
        float(furniture.pose.center_mm[1]),
    )
    corners = [
        (-half_width, -half_depth),
        (half_width, -half_depth),
        (half_width, half_depth),
        (-half_width, half_depth),
    ]
    return Polygon([_transform(center, furniture.pose.rotation_deg, x, y) for x, y in corners])


def effective_clearance(
    furniture: Furniture,
    catalog_item: CatalogItem | None,
) -> Clearance:
    instance = furniture.clearance_mm
    if any((instance.front, instance.back, instance.left, instance.right)):
        return instance
    if catalog_item is not None:
        return catalog_item.clearance
    return instance


def clearance_zones(furniture: Furniture, clearance: Clearance) -> dict[str, Polygon]:
    half_width = furniture.pose.width_mm / 2
    half_depth = furniture.pose.depth_mm / 2
    center = (
        float(furniture.pose.center_mm[0]),
        float(furniture.pose.center_mm[1]),
    )
    local_zones = {
        "front": [
            (-half_width, half_depth),
            (half_width, half_depth),
            (half_width, half_depth + clearance.front),
            (-half_width, half_depth + clearance.front),
        ],
        "back": [
            (-half_width, -half_depth - clearance.back),
            (half_width, -half_depth - clearance.back),
            (half_width, -half_depth),
            (-half_width, -half_depth),
        ],
        "left": [
            (-half_width - clearance.left, -half_depth),
            (-half_width, -half_depth),
            (-half_width, half_depth),
            (-half_width - clearance.left, half_depth),
        ],
        "right": [
            (half_width, -half_depth),
            (half_width + clearance.right, -half_depth),
            (half_width + clearance.right, half_depth),
            (half_width, half_depth),
        ],
    }
    result: dict[str, Polygon] = {}
    for name, corners in local_zones.items():
        if name == "front" and clearance.front == 0:
            continue
        if name == "back" and clearance.back == 0:
            continue
        if name == "left" and clearance.left == 0:
            continue
        if name == "right" and clearance.right == 0:
            continue
        result[name] = Polygon(
            [_transform(center, furniture.pose.rotation_deg, x, y) for x, y in corners]
        )
    return result


def _wall_basis(wall: Wall) -> tuple[tuple[float, float], tuple[float, float]]:
    dx = wall.end_mm[0] - wall.start_mm[0]
    dy = wall.end_mm[1] - wall.start_mm[1]
    length = math.hypot(dx, dy)
    return (dx / length, dy / length), (-dy / length, dx / length)


def _inward_normal(
    wall: Wall,
    opening: Opening,
    room: Room,
) -> tuple[float, float] | None:
    unit, normal = _wall_basis(wall)
    distance = opening.offset_mm + opening.width_mm / 2
    center = (
        wall.start_mm[0] + unit[0] * distance,
        wall.start_mm[1] + unit[1] * distance,
    )
    room_center = room_polygon(room).centroid
    vector = (room_center.x - center[0], room_center.y - center[1])
    opposite = (-normal[0], -normal[1])
    if normal[0] * vector[0] + normal[1] * vector[1] >= (
        opposite[0] * vector[0] + opposite[1] * vector[1]
    ):
        chosen = normal
    else:
        chosen = opposite
    if abs(chosen[0] * vector[0] + chosen[1] * vector[1]) < 1e-9:
        return None
    return chosen


def _opening_zone(
    wall: Wall,
    opening: Opening,
    room: Room,
    width: float,
    depth: float,
) -> Polygon | None:
    normal = _inward_normal(wall, opening, room)
    if normal is None:
        return None
    unit, _ = _wall_basis(wall)
    distance = opening.offset_mm + opening.width_mm / 2
    boundary_point = (
        wall.start_mm[0] + unit[0] * distance,
        wall.start_mm[1] + unit[1] * distance,
    )
    offset = wall.thickness_mm / 2 + depth / 2
    center = (
        boundary_point[0] + normal[0] * offset,
        boundary_point[1] + normal[1] * offset,
    )
    half_width = width / 2
    half_depth = depth / 2
    corners = [
        (
            center[0] - unit[0] * half_width - normal[0] * half_depth,
            center[1] - unit[1] * half_width - normal[1] * half_depth,
        ),
        (
            center[0] + unit[0] * half_width - normal[0] * half_depth,
            center[1] + unit[1] * half_width - normal[1] * half_depth,
        ),
        (
            center[0] + unit[0] * half_width + normal[0] * half_depth,
            center[1] + unit[1] * half_width + normal[1] * half_depth,
        ),
        (
            center[0] - unit[0] * half_width + normal[0] * half_depth,
            center[1] - unit[1] * half_width + normal[1] * half_depth,
        ),
    ]
    return Polygon(corners)


def door_access_zone(
    wall: Wall,
    opening: Opening,
    room: Room,
    config: GeometryConfig,
) -> Polygon | None:
    return _opening_zone(
        wall,
        opening,
        room,
        width=float(config.door_clearance_mm),
        depth=float(config.door_clearance_mm),
    )


def window_access_zone(
    wall: Wall,
    opening: Opening,
    room: Room,
    config: GeometryConfig,
) -> Polygon | None:
    if config.window_access_mm == 0:
        return None
    return _opening_zone(
        wall,
        opening,
        room,
        width=float(opening.width_mm),
        depth=float(config.window_access_mm),
    )


def cell_box(x: float, y: float, resolution: int) -> Polygon:
    return box(x, y, x + resolution, y + resolution)


def point_in_zone(point: tuple[float, float], zone: Polygon) -> bool:
    return bool(zone.covers(Point(point)))
