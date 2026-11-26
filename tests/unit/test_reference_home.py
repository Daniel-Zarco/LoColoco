import json
import math
from collections import defaultdict, deque
from pathlib import Path

from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument
from locoloco_geometry.shapes import room_polygon
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from locoloco_geometry import validate_plan_geometry

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "data/examples/apartment_8_rooms_reference.json"


def load_reference() -> tuple[PlanDocument, Catalog]:
    plan = PlanDocument.model_validate(json.loads(REFERENCE.read_text(encoding="utf-8")))
    catalog = Catalog.model_validate(
        json.loads((ROOT / "data/catalog/furniture-catalog.json").read_text(encoding="utf-8"))
    )
    return plan, catalog


def test_reference_home_has_expected_program() -> None:
    plan, catalog = load_reference()

    assert len(plan.rooms) == 7
    assert len(plan.furniture) == 28
    assert [item.id for item in plan.rooms] == [
        "room_living",
        "room_kitchen",
        "room_bed_1",
        "room_bed_2",
        "room_bath_1",
        "room_bath_2",
        "room_hall",
    ]
    assert sum(room.type == "bedroom" for room in plan.rooms) == 2
    assert sum(room.type == "bathroom" for room in plan.rooms) == 2
    assert sum(room.type == "living_room" for room in plan.rooms) == 1
    assert sum(room.type == "kitchen" for room in plan.rooms) == 1
    assert sum(room.type == "hallway" for room in plan.rooms) == 1

    report = validate_plan_geometry(plan, catalog)
    assert report.valid is True
    assert report.hard_violations == []
    assert all(metrics.connected for metrics in report.rooms.values())
    assert all(metrics.min_aisle_ok for metrics in report.rooms.values())


def test_reference_home_areas_are_coherent() -> None:
    plan, _ = load_reference()
    areas = {room.id: room.area_mm2 / 1_000_000 for room in plan.rooms}

    expected = {
        "room_living": (28.0, 32.0),
        "room_kitchen": (11.5, 14.0),
        "room_bed_1": (16.0, 20.0),
        "room_bed_2": (11.5, 14.0),
        "room_bath_1": (8.5, 11.0),
        "room_bath_2": (5.5, 7.5),
        "room_hall": (12.0, 14.5),
    }
    for room_id, (minimum, maximum) in expected.items():
        assert minimum <= areas[room_id] <= maximum


def test_reference_home_exterior_is_a_continuous_loop() -> None:
    plan, _ = load_reference()
    exterior = [wall for wall in plan.walls if wall.load_bearing]
    assert len(exterior) == 4
    assert all(wall.thickness_mm == 200 for wall in exterior)

    ends = defaultdict(int)
    for wall in exterior:
        ends[tuple(wall.start_mm)] += 1
        ends[tuple(wall.end_mm)] += 1
    assert len(ends) == 4
    assert all(degree == 2 for degree in ends.values())


def test_reference_home_walls_encloses_every_room() -> None:
    plan, _ = load_reference()
    wall_band = unary_union(
        [
            LineString([wall.start_mm, wall.end_mm]).buffer(wall.thickness_mm / 2 + 10)
            for wall in plan.walls
        ]
    )
    for room in plan.rooms:
        uncovered = room_polygon(room).boundary.difference(wall_band)
        assert uncovered.length < 1.0, room.id


def test_reference_home_openings_are_on_real_walls_and_windows_on_facades() -> None:
    plan, _ = load_reference()
    exterior_ids = {wall.id for wall in plan.walls if wall.load_bearing}
    openings = [(wall, opening) for wall in plan.walls for opening in wall.openings]
    assert openings

    for wall, opening in openings:
        assert opening.offset_mm + opening.width_mm <= math.sqrt(wall.length_squared)
        if opening.kind == "window":
            assert wall.id in exterior_ids
        if opening.kind == "door":
            assert opening.width_mm >= 800
            assert opening.room_id is not None
    door_rooms = {opening.room_id for wall, opening in openings if opening.kind == "door"}
    assert door_rooms == {room.id for room in plan.rooms}


def test_reference_home_rooms_are_connected_through_doors() -> None:
    plan, _ = load_reference()
    polygons = {room.id: room_polygon(room) for room in plan.rooms}
    graph = {room.id: set() for room in plan.rooms}

    for wall in plan.walls:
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
            adjacent: set[str] = set()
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


def test_reference_home_rooms_do_not_overlap() -> None:
    plan, _ = load_reference()
    polygons = [(room.id, room_polygon(room)) for room in plan.rooms]
    for index, (first_id, first) in enumerate(polygons):
        for second_id, second in polygons[index + 1 :]:
            assert first.intersection(second).area <= 1.0, (first_id, second_id)
