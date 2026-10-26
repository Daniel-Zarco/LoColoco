from collections.abc import Sequence

from shapely.geometry import Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from spacemind_domain.catalog import Catalog
from spacemind_domain.plan import PlanDocument, Room

from spacemind_geometry.circulation import evaluate_circulation
from spacemind_geometry.models import (
    FixedObstacle,
    GeometryConfig,
    GeometryReport,
    GeometryViolation,
    RoomMetrics,
    Severity,
)
from spacemind_geometry.shapes import (
    clearance_zones,
    door_access_zone,
    effective_clearance,
    furniture_footprint,
    room_polygon,
    window_access_zone,
)

CHECKED_RULES = (
    "R-GEOM-01",
    "R-GEOM-02",
    "R-GEOM-05",
    "R-GEOM-06",
    "R-GEOM-07",
    "R-GEOM-08",
    "R-GEOM-09",
    "R-GEOM-10",
    "R-GEOM-12",
    "R-GEOM-13",
    "R-GEOM-16",
    "R-GEOM-17",
)


def _violation(
    rule_id: str,
    code: str,
    severity: Severity,
    message: str,
    explanation: str,
    entity_ids: list[str] | None = None,
    room_id: str | None = None,
    measured: float | None = None,
    limit: float | None = None,
    unit: str | None = None,
) -> GeometryViolation:
    return GeometryViolation(
        rule_id=rule_id,
        code=code,
        severity=severity,
        message=message,
        explanation=explanation,
        entity_ids=entity_ids or [],
        room_id=room_id,
        measured=measured,
        limit=limit,
        unit=unit,
    )


def _door_zones(
    plan: PlanDocument,
    rooms: dict[str, Room],
    config: GeometryConfig,
) -> tuple[dict[str, list[BaseGeometry]], list[GeometryViolation]]:
    zones: dict[str, list[BaseGeometry]] = {room_id: [] for room_id in rooms}
    violations: list[GeometryViolation] = []
    for wall in plan.walls:
        for opening in wall.openings:
            if opening.kind != "door":
                continue
            if opening.room_id is None or opening.room_id not in rooms:
                violations.append(
                    _violation(
                        "R-GEOM-05",
                        "DOOR_ROOM_MISSING",
                        "hard",
                        "La puerta no tiene una habitación servida válida",
                        f"El hueco {opening.id} no puede validarse sin una habitación asociada.",
                        [opening.id, wall.id],
                    )
                )
                continue
            room = rooms[opening.room_id]
            zone = door_access_zone(wall, opening, room, config)
            if zone is None or zone.area <= 0:
                violations.append(
                    _violation(
                        "R-GEOM-05",
                        "DOOR_ZONE_INVALID",
                        "hard",
                        "No se pudo construir la zona de acceso de la puerta",
                        f"La geometría del hueco {opening.id} no permite una zona interior.",
                        [opening.id, wall.id, room.id],
                        room.id,
                    )
                )
                continue
            clipped = zone.intersection(room_polygon(room))
            if clipped.area <= 0:
                violations.append(
                    _violation(
                        "R-GEOM-05",
                        "DOOR_ZONE_OUTSIDE",
                        "hard",
                        "La zona de acceso de la puerta queda fuera de la habitación",
                        f"El hueco {opening.id} no proyecta una zona interior en {room.id}.",
                        [opening.id, wall.id, room.id],
                        room.id,
                    )
                )
                continue
            zones[room.id].append(clipped)
    return zones, violations


def _check_locked(
    plan: PlanDocument,
    previous: PlanDocument | None,
) -> list[GeometryViolation]:
    if previous is None:
        return []
    current = {furniture.id: furniture for furniture in plan.furniture}
    violations: list[GeometryViolation] = []
    for original in previous.furniture:
        if not original.locked:
            continue
        candidate = current.get(original.id)
        if candidate is None:
            violations.append(
                _violation(
                    "R-GEOM-03",
                    "LOCKED_MISSING",
                    "hard",
                    "Falta un mueble bloqueado del plano original",
                    f"El mueble bloqueado {original.id} no está en la propuesta.",
                    [original.id],
                )
            )
            continue
        if (
            candidate.room_id != original.room_id
            or candidate.pose != original.pose
            or candidate.height_mm != original.height_mm
        ):
            violations.append(
                _violation(
                    "R-GEOM-03",
                    "LOCKED_MOVED",
                    "hard",
                    "Un mueble bloqueado cambió de pose o habitación",
                    f"El mueble bloqueado {original.id} debe conservar su pose y habitación.",
                    [original.id, original.room_id, candidate.room_id],
                    candidate.room_id,
                )
            )
    return violations


def _room_is_rectangle(room: Room) -> bool:
    polygon = room_polygon(room)
    return bool(polygon.is_valid and polygon.equals(box(*polygon.bounds)))


def validate_plan_geometry(
    plan: PlanDocument,
    catalog: Catalog,
    previous_plan: PlanDocument | None = None,
    obstacles: Sequence[FixedObstacle] = (),
    config: GeometryConfig | None = None,
) -> GeometryReport:
    config = config or GeometryConfig()
    hard: list[GeometryViolation] = []
    quality: list[GeometryViolation] = []
    room_metrics: dict[str, RoomMetrics] = {}
    rooms = {room.id: room for room in plan.rooms}
    furniture_by_id = {furniture.id: furniture for furniture in plan.furniture}
    footprints = {
        furniture_id: furniture_footprint(furniture)
        for furniture_id, furniture in furniture_by_id.items()
    }
    catalog_items = {item.code: item for item in catalog.items}
    obstacle_polygons = [obstacle.polygon for obstacle in obstacles]

    hard.extend(_check_locked(plan, previous_plan))

    for furniture in plan.furniture:
        if (
            furniture.pose.width_mm <= 0
            or furniture.pose.depth_mm <= 0
            or furniture.height_mm <= 0
            or furniture.pose.rotation_deg not in {0, 90, 180, 270}
        ):
            hard.append(
                _violation(
                    "R-GEOM-17",
                    "INVALID_DIMENSIONS",
                    "hard",
                    "El mueble tiene dimensiones o rotación inválidas",
                    f"El mueble {furniture.id} debe tener dimensiones positivas y rotación de 90°.",
                    [furniture.id],
                    furniture.room_id,
                )
            )

    door_zones, door_issues = _door_zones(plan, rooms, config)
    hard.extend(door_issues)

    for room in plan.rooms:
        if not _room_is_rectangle(room):
            hard.append(
                _violation(
                    "R-GEOM-16",
                    "ROOM_NOT_RECTANGLE",
                    "hard",
                    "La habitación no es un rectángulo alineado a los ejes",
                    f"La habitación {room.id} no puede validarse como rectángulo del MVP.",
                    [room.id],
                    room.id,
                )
            )
            continue

        polygon = room_polygon(room)
        room_furniture = [furniture for furniture in plan.furniture if furniture.room_id == room.id]
        room_footprints = [footprints[furniture.id] for furniture in room_furniture]
        room_obstacles = [
            obstacle for obstacle in obstacle_polygons if polygon.intersects(obstacle)
        ]

        for furniture in room_furniture:
            catalog_item = catalog_items.get(furniture.catalog_id)
            if catalog_item is None:
                hard.append(
                    _violation(
                        "R-GEOM-08",
                        "CATALOG_ITEM_MISSING",
                        "hard",
                        "El mueble referencia un catálogo inexistente",
                        f"No se puede validar compatibilidad de {furniture.id}.",
                        [furniture.id, furniture.catalog_id],
                        room.id,
                    )
                )
            elif room.type not in catalog_item.room_types:
                hard.append(
                    _violation(
                        "R-GEOM-08",
                        "ROOM_TYPE_INCOMPATIBLE",
                        "hard",
                        "El mueble no es compatible con el tipo de habitación",
                        f"{furniture.id} no admite el tipo {room.type}.",
                        [furniture.id, room.id],
                        room.id,
                    )
                )

            if furniture.height_mm > room.ceiling_height_mm:
                hard.append(
                    _violation(
                        "R-GEOM-07",
                        "FURNITURE_TOO_TALL",
                        "hard",
                        "El mueble supera la altura del techo",
                        f"{furniture.id} supera el techo de {room.ceiling_height_mm} mm.",
                        [furniture.id, room.id],
                        room.id,
                        furniture.height_mm,
                        room.ceiling_height_mm,
                        "mm",
                    )
                )

            if not polygon.buffer(config.wall_tolerance_mm).covers(footprints[furniture.id]):
                outside_area = footprints[furniture.id].difference(polygon).area
                hard.append(
                    _violation(
                        "R-GEOM-01",
                        "OUT_OF_ROOM",
                        "hard",
                        "El mueble no está contenido en la habitación",
                        f"{furniture.id} invade el exterior de {room.id}.",
                        [furniture.id, room.id],
                        room.id,
                        outside_area,
                        config.wall_tolerance_mm,
                        "mm2",
                    )
                )

            if (
                catalog_item is not None
                and catalog_item.wall_affinity != "none"
                and footprints[furniture.id].distance(polygon.boundary) > config.wall_tolerance_mm
            ):
                quality.append(
                    _violation(
                        "R-GEOM-10",
                        "WALL_AFFINITY",
                        "quality",
                        "El mueble no está junto a una pared",
                        f"{furniture.id} requiere afinidad de pared.",
                        [furniture.id, room.id],
                        room.id,
                    )
                )

        for index, first in enumerate(room_furniture):
            for second in room_furniture[index + 1 :]:
                overlap = footprints[first.id].intersection(footprints[second.id]).area
                if overlap > config.overlap_tolerance_mm2:
                    hard.append(
                        _violation(
                            "R-GEOM-02",
                            "OVERLAP",
                            "hard",
                            "Dos muebles se solapan",
                            f"{first.id} y {second.id} comparten {overlap:.3f} mm².",
                            [first.id, second.id],
                            room.id,
                            overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )

        for furniture in room_furniture:
            for obstacle in room_obstacles:
                overlap = footprints[furniture.id].intersection(obstacle).area
                if overlap > config.overlap_tolerance_mm2:
                    hard.append(
                        _violation(
                            "R-GEOM-02",
                            "OBSTACLE_COLLISION",
                            "hard",
                            "El mueble choca con un obstáculo fijo",
                            f"{furniture.id} invade un obstáculo fijo.",
                            [furniture.id],
                            room.id,
                            overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )

            catalog_item = catalog_items.get(furniture.catalog_id)
            clearance = effective_clearance(furniture, catalog_item)
            for direction, zone in clearance_zones(furniture, clearance).items():
                for other in room_furniture:
                    if other.id == furniture.id:
                        continue
                    overlap = zone.intersection(footprints[other.id]).area
                    if overlap > config.overlap_tolerance_mm2:
                        quality.append(
                            _violation(
                                "R-GEOM-12",
                                "CLEARANCE_BLOCKED",
                                "quality",
                                "El espacio de seguridad está ocupado",
                                f"El clearance {direction} de {furniture.id} choca con {other.id}.",
                                [furniture.id, other.id],
                                room.id,
                                overlap,
                                config.overlap_tolerance_mm2,
                                "mm2",
                            )
                        )
                for obstacle in room_obstacles:
                    overlap = zone.intersection(obstacle).area
                    if overlap > config.overlap_tolerance_mm2:
                        quality.append(
                            _violation(
                                "R-GEOM-12",
                                "CLEARANCE_BLOCKED",
                                "quality",
                                "El espacio de seguridad está ocupado por un obstáculo",
                                f"Obstáculo en el clearance {direction} de {furniture.id}.",
                                [furniture.id],
                                room.id,
                                overlap,
                                config.overlap_tolerance_mm2,
                                "mm2",
                            )
                        )

        for wall in plan.walls:
            for opening in wall.openings:
                if opening.kind != "window" or opening.room_id != room.id:
                    continue
                if opening.sill_mm is None:
                    continue
                window_zone = window_access_zone(wall, opening, room, config)
                if window_zone is None:
                    continue
                clipped_zone = window_zone.intersection(polygon)
                if clipped_zone.area <= 0:
                    continue
                for furniture in room_furniture:
                    overlap = footprints[furniture.id].intersection(clipped_zone).area
                    if (
                        overlap > config.overlap_tolerance_mm2
                        and furniture.height_mm > opening.sill_mm
                    ):
                        quality.append(
                            _violation(
                                "R-GEOM-09",
                                "WINDOW_BLOCKED",
                                "quality",
                                "Un mueble alto bloquea la ventana",
                                f"{furniture.id} supera el antepecho de {opening.sill_mm} mm.",
                                [furniture.id, opening.id],
                                room.id,
                                furniture.height_mm,
                                opening.sill_mm,
                                "mm",
                            )
                        )

        for door_zone in door_zones.get(room.id, []):
            for furniture in room_furniture:
                overlap = footprints[furniture.id].intersection(door_zone).area
                if overlap > config.overlap_tolerance_mm2:
                    hard.append(
                        _violation(
                            "R-GEOM-05",
                            "DOOR_BLOCKED",
                            "hard",
                            "La zona de acceso de una puerta está ocupada",
                            f"{furniture.id} invade la zona de acceso de una puerta.",
                            [furniture.id],
                            room.id,
                            overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )
            for obstacle in room_obstacles:
                overlap = door_zone.intersection(obstacle).area
                if overlap > config.overlap_tolerance_mm2:
                    hard.append(
                        _violation(
                            "R-GEOM-05",
                            "DOOR_BLOCKED",
                            "hard",
                            "Un obstáculo fijo bloquea una puerta",
                            f"La zona de acceso de {room.id} está ocupada por un obstáculo.",
                            [room.id],
                            room.id,
                            overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )

        circulation = evaluate_circulation(
            polygon,
            [*room_footprints, *room_obstacles],
            door_zones.get(room.id, []),
            config,
        )
        if circulation.door_access_missing:
            hard.append(
                _violation(
                    "R-GEOM-13",
                    "NO_DOOR_ACCESS",
                    "hard",
                    "La habitación no tiene puertas válidas para circulación",
                    f"No se encontró una zona de acceso en {room.id}.",
                    [room.id],
                    room.id,
                )
            )
        elif not circulation.free_connected:
            hard.append(
                _violation(
                    "R-GEOM-13",
                    "CIRCULATION_DISCONNECTED",
                    "hard",
                    "La circulación no conecta las puertas con el punto de uso",
                    f"En {room.id} no hay una ruta libre entre todas las puertas y el centro.",
                    [room.id],
                    room.id,
                )
            )
        elif not circulation.connected or not circulation.min_aisle_ok:
            hard.append(
                _violation(
                    "R-GEOM-06",
                    "AISLE_TOO_NARROW",
                    "hard",
                    "El pasillo mínimo no es alcanzable",
                    f"En {room.id} no hay una ruta de {config.min_aisle_mm} mm.",
                    [room.id],
                    room.id,
                    config.min_aisle_mm,
                    config.min_aisle_mm,
                    "mm",
                )
            )

        occupied_geometry = unary_union([*room_footprints, *room_obstacles])
        occupied_in_room = (
            occupied_geometry.intersection(polygon) if not occupied_geometry.is_empty else Polygon()
        )
        occupied_area = occupied_in_room.area
        free_area = max(0.0, polygon.area - occupied_area)
        room_metrics[room.id] = RoomMetrics(
            room_id=room.id,
            area_mm2=round(polygon.area),
            occupied_area_mm2=round(occupied_area),
            free_area_mm2=round(free_area),
            free_ratio=round(free_area / polygon.area, 6) if polygon.area else 0.0,
            passable_area_mm2=circulation.passable_area_mm2,
            passable_ratio=circulation.passable_ratio,
            door_count=len(door_zones.get(room.id, [])),
            free_connected=circulation.free_connected,
            connected=circulation.connected,
            min_aisle_ok=circulation.min_aisle_ok,
            grid_resolution_mm=config.grid_resolution_mm,
        )

    checked_rules = list(CHECKED_RULES)
    if previous_plan is not None:
        checked_rules.append("R-GEOM-03")

    return GeometryReport(
        valid=not hard,
        hard_violations=hard,
        quality_violations=quality,
        rooms=room_metrics,
        checked_rules=sorted(set(checked_rules)),
        config=config,
    )
