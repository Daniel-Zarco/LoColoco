import math
from collections import deque

from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument
from locoloco_geometry.shapes import room_polygon
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from locoloco_geometry import validate_plan_geometry


def test_modern_home_program_and_geometry(modern_plan: PlanDocument, catalog: Catalog) -> None:
    plan = modern_plan
    assert len(plan.rooms) == 7
    assert len(plan.furniture) == 34
    assert sum(room.type == "bedroom" for room in plan.rooms) == 3
    assert sum(room.type == "bathroom" for room in plan.rooms) == 1
    assert sum(room.type == "hallway" for room in plan.rooms) == 1

    report = validate_plan_geometry(plan, catalog)
    assert report.valid is True
    assert report.hard_violations == []
    assert all(metrics.connected for metrics in report.rooms.values())
    assert all(metrics.min_aisle_ok for metrics in report.rooms.values())


def test_modern_home_areas(modern_plan: PlanDocument) -> None:
    areas = {room.id: room.area_mm2 / 1_000_000 for room in modern_plan.rooms}
    assert 47.0 <= areas["room_living"] + areas["room_kitchen"] <= 50.0
    assert 20.0 <= areas["room_bed_1"] <= 22.0
    assert 12.5 <= areas["room_bed_2"] <= 14.0
    assert 11.5 <= areas["room_bed_3"] <= 13.0
    assert 15.0 <= areas["room_bath_1"] <= 17.0
    assert 9.5 <= areas["room_hall"] <= 10.5


def test_modern_home_open_kitchen_has_no_opaque_partition(modern_plan: PlanDocument) -> None:
    partition = next(wall for wall in modern_plan.walls if wall.id == "wall_kitchen_living")
    assert partition.thickness_mm == 100
    assert {opening.room_id for opening in partition.openings} == {
        "room_living",
        "room_kitchen",
    }
    assert sum(opening.width_mm for opening in partition.openings) == int(
        partition.length_squared**0.5
    )
    assert all(opening.height_mm == partition.height_mm for opening in partition.openings)


def test_modern_home_exterior_loop_and_enclosure(modern_plan: PlanDocument) -> None:
    exterior = [wall for wall in modern_plan.walls if wall.load_bearing]
    assert len(exterior) == 4
    assert all(wall.thickness_mm == 200 for wall in exterior)

    ends = {}
    for wall in exterior:
        for point in (tuple(wall.start_mm), tuple(wall.end_mm)):
            ends[point] = ends.get(point, 0) + 1
    assert len(ends) == 4
    assert all(degree == 2 for degree in ends.values())

    wall_band = unary_union(
        [
            LineString([wall.start_mm, wall.end_mm]).buffer(wall.thickness_mm / 2 + 10)
            for wall in modern_plan.walls
        ]
    )
    for room in modern_plan.rooms:
        assert room_polygon(room).boundary.difference(wall_band).length < 1.0, room.id


def test_modern_home_openings_and_room_overlaps(modern_plan: PlanDocument) -> None:
    exterior_ids = {wall.id for wall in modern_plan.walls if wall.load_bearing}
    openings = [(wall, opening) for wall in modern_plan.walls for opening in wall.openings]
    for wall, opening in openings:
        assert opening.offset_mm + opening.width_mm <= math.sqrt(wall.length_squared)
        if opening.kind == "window":
            assert wall.id in exterior_ids
        if opening.kind == "door":
            assert opening.width_mm >= 800
            assert opening.room_id is not None

    door_rooms = {opening.room_id for _, opening in openings if opening.kind == "door"}
    assert door_rooms == {room.id for room in modern_plan.rooms}

    polygons = [(room.id, room_polygon(room)) for room in modern_plan.rooms]
    for index, (first_id, first) in enumerate(polygons):
        for second_id, second in polygons[index + 1 :]:
            assert first.intersection(second).area <= 1.0, (first_id, second_id)


def test_modern_home_rooms_are_connected(modern_plan: PlanDocument) -> None:
    polygons = {room.id: room_polygon(room) for room in modern_plan.rooms}
    graph = {room.id: set() for room in modern_plan.rooms}
    for wall in modern_plan.walls:
        dx = wall.end_mm[0] - wall.start_mm[0]
        dy = wall.end_mm[1] - wall.start_mm[1]
        length = math.hypot(dx, dy)
        nx, ny = -dy / length, dx / length
        for opening in wall.openings:
            if opening.kind != "door" or opening.room_id is None:
                continue
            distance = opening.offset_mm + opening.width_mm / 2
            center = (
                wall.start_mm[0] + dx / length * distance,
                wall.start_mm[1] + dy / length * distance,
            )
            adjacent = set()
            for scale in (200, -200):
                point = Point(center[0] + nx * scale, center[1] + ny * scale)
                adjacent.update(
                    room_id
                    for room_id, polygon in polygons.items()
                    if polygon.buffer(2).covers(point)
                )
            if opening.room_id in adjacent and len(adjacent) > 1:
                other = next(iter(adjacent - {opening.room_id}))
                graph[opening.room_id].add(other)
                graph[other].add(opening.room_id)

    assert all(graph[room_id] for room_id in graph)
    reachable = {"room_hall"}
    queue = deque(["room_hall"])
    while queue:
        current = queue.popleft()
        for neighbour in graph[current] - reachable:
            reachable.add(neighbour)
            queue.append(neighbour)
    assert reachable == set(graph)
