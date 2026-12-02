import math

from locoloco_domain.catalog import CatalogItem
from locoloco_domain.common import Clearance
from locoloco_domain.plan import Furniture, Opening, Room, Wall
from shapely.geometry import Point, Polygon, box

from locoloco_geometry.models import GeometryConfig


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
    # A hinged door must keep its full leaf width clear. A sliding/open door
    # (no swing metadata) only needs a usable clear band of door_clearance_mm.
    width = (
        float(opening.width_mm)
        if opening.swing is not None
        else float(min(opening.width_mm, config.door_clearance_mm))
    )
    return _opening_zone(
        wall,
        opening,
        room,
        width=width,
        depth=float(config.door_clearance_mm),
    )


def passage_access_zone(
    wall: Wall,
    opening: Opening,
    room: Room,
    config: GeometryConfig,
) -> Polygon | None:
    return _opening_zone(
        wall,
        opening,
        room,
        width=float(min(opening.width_mm, config.passage_clearance_mm)),
        depth=float(config.passage_clearance_mm),
    )


def opening_access_zone(
    wall: Wall,
    opening: Opening,
    room: Room,
    config: GeometryConfig,
) -> Polygon | None:
    if opening.kind == "door":
        return door_access_zone(wall, opening, room, config)
    if opening.kind == "passage":
        return passage_access_zone(wall, opening, room, config)
    return None


def _rotate(vector: tuple[float, float], angle_deg: float) -> tuple[float, float]:
    radians = math.radians(angle_deg)
    cos = math.cos(radians)
    sin = math.sin(radians)
    return (
        vector[0] * cos - vector[1] * sin,
        vector[0] * sin + vector[1] * cos,
    )


def door_swing_zone(
    wall: Wall,
    opening: Opening,
    room: Room,
    config: GeometryConfig,
) -> Polygon | None:
    """Sector swept by the door leaf on the side where it actually opens.

    The sector starts at the closed leaf (along the wall) and ends at the
    declared opening angle, always towards the room being checked. The room
    whose geometry is being protected must be the room into which the leaf
    opens; the other side is handled by the access zone and by the other room
    call.
    """

    del config  # kept in the signature to mirror the other opening helpers
    if opening.swing is None or opening.room_id is None:
        return None
    if opening.swing.angle_deg <= 0:
        return None
    if opening.swing.side == "interior" and room.id != opening.room_id:
        return None
    if opening.swing.side == "exterior" and room.id == opening.room_id:
        return None

    normal = _inward_normal(wall, opening, room)
    if normal is None:
        return None
    unit, _ = _wall_basis(wall)
    hinge_distance = (
        opening.offset_mm
        if opening.swing.hinge == "start"
        else opening.offset_mm + opening.width_mm
    )
    hinge = (
        wall.start_mm[0] + unit[0] * hinge_distance,
        wall.start_mm[1] + unit[1] * hinge_distance,
    )
    closed = unit if opening.swing.hinge == "start" else (-unit[0], -unit[1])
    cross = closed[0] * normal[1] - closed[1] * normal[0]
    sign = 1.0 if cross >= 0 else -1.0
    end = _rotate(closed, sign * opening.swing.angle_deg)
    if end[0] * normal[0] + end[1] * normal[1] < 0:
        sign = -sign
    radius = float(opening.width_mm)
    steps = max(2, math.ceil(opening.swing.angle_deg / 10))
    points = [hinge]
    for index in range(steps + 1):
        fraction = index / steps
        vector = _rotate(closed, sign * opening.swing.angle_deg * fraction)
        points.append((hinge[0] + vector[0] * radius, hinge[1] + vector[1] * radius))
    return Polygon(points)


def use_space_zones(
    furniture: Furniture,
    catalog_item: CatalogItem | None,
) -> dict[str, Polygon]:
    return clearance_zones(furniture, effective_clearance(furniture, catalog_item))


# Minimum physical sharing matrix. It only says which categories may share a
# use zone when they are already close enough to overlap; it does not impose
# proximity or grouping. Categories not listed here never share.
_SHARED_USE_PAIRS = {
    frozenset({"table", "chair"}),
    frozenset({"table", "armchair"}),
    frozenset({"table", "sofa"}),
    frozenset({"table", "tv_stand"}),
    frozenset({"table"}),
    frozenset({"bed", "nightstand"}),
    frozenset({"bed", "dresser"}),
    frozenset({"sofa", "armchair"}),
    frozenset({"sofa", "tv_stand"}),
    frozenset({"sofa", "table"}),
    frozenset({"armchair", "tv_stand"}),
    frozenset({"desk", "chair"}),
    frozenset({"counter", "appliance"}),
    frozenset({"counter", "chair"}),
    frozenset({"counter"}),
    frozenset({"appliance"}),
    frozenset({"bathroom_fixture"}),
}


def use_space_sharing_compatible(
    first: Furniture,
    first_footprint: Polygon,
    first_zones: dict[str, Polygon],
    first_catalog: CatalogItem | None,
    second: Furniture,
    second_footprint: Polygon,
    second_zones: dict[str, Polygon],
    second_catalog: CatalogItem | None,
    tolerance_mm2: float,
) -> bool:
    """Whether two already-overlapping use spaces may share the same area.

    The test is category-based and deliberately narrow. It does not move,
    group, or rank furniture; it only prevents unrelated categories (for
    example a wardrobe and a bed) from being treated as compatible users of the
    same space. Fixed obstacles have no category and never share.
    """

    del first_footprint, first_zones, second_footprint, second_zones, tolerance_mm2
    if first.id == second.id:
        return True
    if first_catalog is None or second_catalog is None:
        return False
    return frozenset({first_catalog.category, second_catalog.category}) in _SHARED_USE_PAIRS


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
