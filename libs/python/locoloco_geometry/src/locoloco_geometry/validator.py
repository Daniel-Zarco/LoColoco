from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

from locoloco_domain.catalog import Catalog, CatalogItem
from locoloco_domain.plan import Furniture, PlanDocument, Room
from shapely.geometry import Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from locoloco_geometry.circulation import evaluate_circulation
from locoloco_geometry.models import (
    FixedObstacle,
    GeometryConfig,
    GeometryReport,
    GeometryViolation,
    RoomMetrics,
    Severity,
)
from locoloco_geometry.shapes import (
    door_swing_zone,
    furniture_footprint,
    opening_access_zone,
    room_polygon,
    use_space_sharing_compatible,
    use_space_zones,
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


@dataclass(frozen=True)
class _OpeningZone:
    zone: BaseGeometry
    opening_id: str
    kind: str


@dataclass(frozen=True)
class _WindowZone:
    zone: BaseGeometry
    sill_mm: int
    opening_id: str


def _opening_zones(
    plan: PlanDocument,
    rooms: dict[str, Room],
    config: GeometryConfig,
    focus_room_ids: set[str] | None = None,
) -> tuple[
    dict[str, list[_OpeningZone]],
    dict[str, list[_OpeningZone]],
    dict[str, list[_WindowZone]],
    list[GeometryViolation],
]:
    access: dict[str, list[_OpeningZone]] = {room_id: [] for room_id in rooms}
    swings: dict[str, list[_OpeningZone]] = {room_id: [] for room_id in rooms}
    windows: dict[str, list[_WindowZone]] = {room_id: [] for room_id in rooms}
    violations: list[GeometryViolation] = []
    for wall in plan.walls:
        for opening in wall.openings:
            if opening.kind in {"door", "passage"} and (
                opening.room_id is None or opening.room_id not in rooms
            ):
                violations.append(
                    _violation(
                        "R-GEOM-05",
                        "DOOR_ROOM_MISSING",
                        "hard",
                        "La abertura no tiene una habitación servida válida",
                        f"El hueco {opening.id} no puede validarse sin una habitación asociada.",
                        [opening.id, wall.id],
                    )
                )
                continue
            for room_id, room in rooms.items():
                if focus_room_ids is not None and room_id not in focus_room_ids:
                    continue
                polygon = room_polygon(room)
                if opening.kind in {"door", "passage"}:
                    zone = opening_access_zone(wall, opening, room, config)
                    if zone is not None:
                        clipped = zone.intersection(polygon)
                        if clipped.area > 0:
                            access[room_id].append(
                                _OpeningZone(
                                    zone=clipped,
                                    opening_id=opening.id,
                                    kind=opening.kind,
                                )
                            )
                    swing = door_swing_zone(wall, opening, room, config)
                    if swing is not None:
                        clipped_swing = swing.intersection(polygon)
                        if clipped_swing.area > 0:
                            swings[room_id].append(
                                _OpeningZone(
                                    zone=clipped_swing,
                                    opening_id=opening.id,
                                    kind=opening.kind,
                                )
                            )
                elif opening.kind == "window" and opening.sill_mm is not None:
                    zone = window_access_zone(wall, opening, room, config)
                    if zone is not None:
                        clipped = zone.intersection(polygon)
                        if clipped.area > 0:
                            windows[room_id].append(
                                _WindowZone(
                                    zone=clipped,
                                    sill_mm=opening.sill_mm,
                                    opening_id=opening.id,
                                )
                            )
    return access, swings, windows, violations


def _check_furniture_integrity(
    plan: PlanDocument,
    previous: PlanDocument | None,
) -> list[GeometryViolation]:
    if previous is None:
        return []
    current_ids = {furniture.id for furniture in plan.furniture}
    previous_ids = {furniture.id for furniture in previous.furniture}
    violations: list[GeometryViolation] = []
    for furniture_id in sorted(previous_ids - current_ids):
        violations.append(
            _violation(
                "R-GEOM-03",
                "FURNITURE_MISSING",
                "hard",
                "Falta un mueble del plano original",
                f"El mueble {furniture_id} no está en la propuesta.",
                [furniture_id],
            )
        )
    for furniture_id in sorted(current_ids - previous_ids):
        violations.append(
            _violation(
                "R-GEOM-03",
                "FURNITURE_ADDED",
                "hard",
                "La propuesta contiene un mueble que no estaba en el plano original",
                f"El mueble {furniture_id} no pertenece al plano base.",
                [furniture_id],
            )
        )
    return violations


def _use_space_violations(
    room: Room,
    room_furniture: Sequence[Furniture],
    room_obstacles: Sequence[BaseGeometry],
    footprints: dict[str, Polygon],
    catalog_items: dict[str, CatalogItem],
    config: GeometryConfig,
) -> list[GeometryViolation]:
    violations: list[GeometryViolation] = []
    room_polygon_value = room_polygon(room)
    zones_by_id: dict[str, dict[str, Polygon]] = {}
    for furniture in room_furniture:
        zones: dict[str, Polygon] = {}
        for direction, zone in use_space_zones(
            furniture,
            catalog_items.get(furniture.catalog_id),
        ).items():
            clipped = zone.intersection(room_polygon_value)
            if clipped.area > config.overlap_tolerance_mm2:
                zones[direction] = cast(Polygon, clipped)
        zones_by_id[furniture.id] = zones

    for furniture in room_furniture:
        catalog_item = catalog_items.get(furniture.catalog_id)
        zones = zones_by_id[furniture.id]
        for direction, zone in zones.items():
            for obstacle in room_obstacles:
                overlap = zone.intersection(obstacle).area
                if overlap > config.overlap_tolerance_mm2:
                    violations.append(
                        _violation(
                            "R-GEOM-12",
                            "USE_SPACE_BLOCKED",
                            "hard",
                            "El espacio de uso está ocupado por un obstáculo fijo",
                            f"El espacio {direction} de {furniture.id} invade un obstáculo.",
                            [furniture.id],
                            room.id,
                            overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )
            for other in room_furniture:
                if other.id == furniture.id:
                    continue
                if furniture.locked and other.locked:
                    # Pre-existing locked furniture is not moved by this
                    # solver run; its own legacy overlap is not a new defect.
                    continue
                other_catalog = catalog_items.get(other.catalog_id)
                other_zones = zones_by_id[other.id]
                compatible = use_space_sharing_compatible(
                    furniture,
                    footprints[furniture.id],
                    zones,
                    catalog_item,
                    other,
                    footprints[other.id],
                    other_zones,
                    other_catalog,
                    config.overlap_tolerance_mm2,
                )
                footprint_overlap = zone.intersection(footprints[other.id]).area
                if footprint_overlap > config.overlap_tolerance_mm2 and not compatible:
                    violations.append(
                        _violation(
                            "R-GEOM-12",
                            "USE_SPACE_BLOCKED",
                            "hard",
                            "El espacio de uso está ocupado por otro mueble",
                            f"El espacio {direction} de {furniture.id} choca con {other.id}.",
                            [furniture.id, other.id],
                            room.id,
                            footprint_overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )
                for other_direction, other_zone in other_zones.items():
                    overlap = zone.intersection(other_zone).area
                    if overlap > config.overlap_tolerance_mm2 and not compatible:
                        violations.append(
                            _violation(
                                "R-GEOM-12",
                                "USE_SPACE_OVERLAP",
                                "hard",
                                "Dos espacios de uso incompatibles se solapan",
                                (
                                    f"El espacio {direction} de {furniture.id} se solapa "
                                    f"con el {other_direction} de {other.id}."
                                ),
                                [furniture.id, other.id],
                                room.id,
                                overlap,
                                config.overlap_tolerance_mm2,
                                "mm2",
                            )
                        )
    return violations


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
    focus_room_ids: Sequence[str] | None = None,
    baseline_report: GeometryReport | None = None,
) -> GeometryReport:
    """Validate a plan, optionally limiting room geometry to changed rooms.

    ``focus_room_ids`` is an internal performance path used by the solver while
    it probes candidate assignments. Global integrity/locking checks still run
    for the whole plan. Unchanged room metrics are copied from
    ``baseline_report`` (the already validated base plan), so the returned
    report keeps the same full shape as a normal validation.
    """

    config = config or GeometryConfig()
    hard: list[GeometryViolation] = []
    quality: list[GeometryViolation] = []
    room_metrics: dict[str, RoomMetrics] = {}
    rooms = {room.id: room for room in plan.rooms}
    active_room_ids = (
        None
        if focus_room_ids is None
        else {room_id for room_id in focus_room_ids if room_id in rooms}
    )
    furniture_by_id = {furniture.id: furniture for furniture in plan.furniture}
    footprints = {
        furniture_id: furniture_footprint(furniture)
        for furniture_id, furniture in furniture_by_id.items()
    }
    catalog_items = {item.code: item for item in catalog.items}
    obstacle_polygons = [obstacle.polygon for obstacle in obstacles]

    hard.extend(_check_furniture_integrity(plan, previous_plan))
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

    access_zones, swing_zones, window_zones, opening_issues = _opening_zones(
        plan,
        rooms,
        config,
        active_room_ids,
    )
    hard.extend(opening_issues)

    for room in plan.rooms:
        if active_room_ids is not None and room.id not in active_room_ids:
            continue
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

        hard.extend(
            _use_space_violations(
                room,
                room_furniture,
                room_obstacles,
                footprints,
                catalog_items,
                config,
            )
        )

        for access in access_zones.get(room.id, []):
            for furniture in room_furniture:
                overlap = footprints[furniture.id].intersection(access.zone).area
                if overlap > config.overlap_tolerance_mm2:
                    hard.append(
                        _violation(
                            "R-GEOM-05",
                            "DOOR_BLOCKED" if access.kind == "door" else "PASSAGE_BLOCKED",
                            "hard",
                            "La zona de acceso de una abertura está ocupada",
                            f"{furniture.id} invade {access.opening_id}.",
                            [furniture.id, access.opening_id],
                            room.id,
                            overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )
            for obstacle in room_obstacles:
                overlap = access.zone.intersection(obstacle).area
                if overlap > config.overlap_tolerance_mm2:
                    hard.append(
                        _violation(
                            "R-GEOM-05",
                            "DOOR_BLOCKED" if access.kind == "door" else "PASSAGE_BLOCKED",
                            "hard",
                            "Un obstáculo fijo bloquea una abertura",
                            f"La abertura {access.opening_id} está ocupada por un obstáculo.",
                            [access.opening_id, room.id],
                            room.id,
                            overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )

        for swing in swing_zones.get(room.id, []):
            for furniture in room_furniture:
                overlap = footprints[furniture.id].intersection(swing.zone).area
                if overlap > config.overlap_tolerance_mm2:
                    hard.append(
                        _violation(
                            "R-GEOM-05",
                            "DOOR_SWING_BLOCKED",
                            "hard",
                            "Un mueble invade el barrido de una puerta",
                            f"{furniture.id} ocupa el barrido de {swing.opening_id}.",
                            [furniture.id, swing.opening_id],
                            room.id,
                            overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )
            for obstacle in room_obstacles:
                overlap = swing.zone.intersection(obstacle).area
                if overlap > config.overlap_tolerance_mm2:
                    hard.append(
                        _violation(
                            "R-GEOM-05",
                            "DOOR_SWING_BLOCKED",
                            "hard",
                            "Un obstáculo fijo bloquea el barrido de una puerta",
                            f"El barrido de {swing.opening_id} está ocupado.",
                            [swing.opening_id, room.id],
                            room.id,
                            overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )

        for window in window_zones.get(room.id, []):
            for furniture in room_furniture:
                if furniture.height_mm <= window.sill_mm:
                    continue
                overlap = footprints[furniture.id].intersection(window.zone).area
                if overlap > config.overlap_tolerance_mm2:
                    hard.append(
                        _violation(
                            "R-GEOM-09",
                            "WINDOW_BLOCKED",
                            "hard",
                            "Un mueble alto bloquea la ventana",
                            f"{furniture.id} supera el antepecho de {window.sill_mm} mm.",
                            [furniture.id, window.opening_id],
                            room.id,
                            furniture.height_mm,
                            window.sill_mm,
                            "mm",
                        )
                    )
            for obstacle in room_obstacles:
                overlap = window.zone.intersection(obstacle).area
                if overlap > config.overlap_tolerance_mm2:
                    hard.append(
                        _violation(
                            "R-GEOM-09",
                            "WINDOW_BLOCKED",
                            "hard",
                            "Un obstáculo fijo bloquea la ventana",
                            f"El acceso de {window.opening_id} está ocupado.",
                            [window.opening_id, room.id],
                            room.id,
                            overlap,
                            config.overlap_tolerance_mm2,
                            "mm2",
                        )
                    )

        access_geometries = [access.zone for access in access_zones.get(room.id, [])]
        circulation = evaluate_circulation(
            polygon,
            [*room_footprints, *room_obstacles],
            access_geometries,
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
            door_count=len(access_zones.get(room.id, [])),
            free_connected=circulation.free_connected,
            connected=circulation.connected,
            min_aisle_ok=circulation.min_aisle_ok,
            grid_resolution_mm=config.grid_resolution_mm,
        )

    if active_room_ids is not None and baseline_report is not None:
        for room in plan.rooms:
            if room.id in active_room_ids:
                continue
            baseline_metrics = baseline_report.rooms.get(room.id)
            if baseline_metrics is not None:
                room_metrics[room.id] = baseline_metrics
        room_metrics = {
            room.id: room_metrics[room.id] for room in plan.rooms if room.id in room_metrics
        }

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
