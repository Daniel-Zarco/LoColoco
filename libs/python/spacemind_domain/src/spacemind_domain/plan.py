import itertools
from typing import Literal, Self

from pydantic import Field, model_validator

from spacemind_domain.common import (
    CanonicalId,
    CanonicalModel,
    Clearance,
    NonNegativeMm,
    Point,
    PositiveMm,
)

RoomType = Literal[
    "living_room",
    "bedroom",
    "kitchen",
    "bathroom",
    "office",
    "dining",
    "hallway",
    "storage",
    "other",
]
OpeningKind = Literal["door", "window", "passage"]
RotationDeg = Literal[0, 90, 180, 270]
WallAffinity = Literal["none", "back", "side"]


class CoordinateSystem(CanonicalModel):
    origin: Literal["top-left"]
    x_axis: Literal["right"]
    y_axis: Literal["down"]
    rotation: Literal["clockwise"]


class DoorSwing(CanonicalModel):
    hinge: Literal["start", "end"]
    side: Literal["interior", "exterior"]
    angle_deg: int = Field(ge=0, le=180)


class Room(CanonicalModel):
    id: CanonicalId
    name: str = Field(min_length=1, max_length=120)
    type: RoomType
    polygon_mm: list[Point] = Field(min_length=4, max_length=4)
    ceiling_height_mm: PositiveMm

    @model_validator(mode="after")
    def validate_rectangle(self) -> Self:
        points = [tuple(point) for point in self.polygon_mm]
        xs = {point[0] for point in points}
        ys = {point[1] for point in points}

        if len(points) != 4 or len(xs) != 2 or len(ys) != 2:
            raise ValueError("la habitación debe ser un rectángulo alineado a los ejes")

        corners = {(x, y) for x in xs for y in ys}
        if set(points) != corners:
            raise ValueError("la habitación debe usar las cuatro esquinas del rectángulo")

        closed = [*points, points[0]]
        for start, end in itertools.pairwise(closed):
            both_equal = start[0] == end[0] and start[1] == end[1]
            neither_equal = start[0] != end[0] and start[1] != end[1]
            if both_equal or neither_equal:
                raise ValueError("los vértices deben recorrer el rectángulo en orden")

        return self

    @property
    def area_mm2(self) -> int:
        xs = [point[0] for point in self.polygon_mm]
        ys = [point[1] for point in self.polygon_mm]
        return (max(xs) - min(xs)) * (max(ys) - min(ys))

    @property
    def centroid_mm(self) -> list[int]:
        xs = [point[0] for point in self.polygon_mm]
        ys = [point[1] for point in self.polygon_mm]
        return [(min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2]


class Opening(CanonicalModel):
    id: CanonicalId
    kind: OpeningKind
    offset_mm: NonNegativeMm
    width_mm: PositiveMm
    height_mm: PositiveMm
    sill_mm: NonNegativeMm | None = None
    room_id: CanonicalId | None = None
    swing: DoorSwing | None = None

    @model_validator(mode="after")
    def validate_swing(self) -> Self:
        if self.swing is not None and self.kind != "door":
            raise ValueError("solo las puertas pueden tener swing")
        return self


class Wall(CanonicalModel):
    id: CanonicalId
    start_mm: Point
    end_mm: Point
    thickness_mm: PositiveMm
    height_mm: PositiveMm
    load_bearing: bool = False
    openings: list[Opening] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_geometry(self) -> Self:
        dx = self.end_mm[0] - self.start_mm[0]
        dy = self.end_mm[1] - self.start_mm[1]
        length_squared = dx * dx + dy * dy
        if length_squared == 0:
            raise ValueError("el muro debe tener longitud positiva")

        opening_ids = [opening.id for opening in self.openings]
        if len(opening_ids) != len(set(opening_ids)):
            raise ValueError("los huecos de un muro deben tener ids únicos")

        for opening in self.openings:
            if opening.height_mm > self.height_mm:
                raise ValueError(f"el hueco {opening.id} supera la altura del muro")
            if (opening.offset_mm + opening.width_mm) ** 2 > length_squared:
                raise ValueError(f"el hueco {opening.id} se sale del muro")
            if (
                opening.kind == "window"
                and opening.sill_mm is not None
                and opening.sill_mm + opening.height_mm > self.height_mm
            ):
                raise ValueError(f"la ventana {opening.id} supera la altura del muro")

        return self

    @property
    def length_squared(self) -> int:
        dx = self.end_mm[0] - self.start_mm[0]
        dy = self.end_mm[1] - self.start_mm[1]
        return dx * dx + dy * dy


class Pose(CanonicalModel):
    center_mm: Point
    width_mm: PositiveMm
    depth_mm: PositiveMm
    rotation_deg: RotationDeg


class Furniture(CanonicalModel):
    id: CanonicalId
    catalog_id: CanonicalId
    room_id: CanonicalId
    label: str = Field(min_length=1, max_length=120)
    pose: Pose
    height_mm: PositiveMm
    locked: bool = False
    clearance_mm: Clearance = Field(default_factory=Clearance)
    group_key: str | None = Field(default=None, max_length=128)
    tags: list[str] = Field(default_factory=list)


class PlanMetadata(CanonicalModel):
    source: str | None = None
    notes: str | None = None
    created_at: str | None = None


class PlanDocument(CanonicalModel):
    schema_version: Literal["0.1.0"]
    catalog_version: str = Field(min_length=1, max_length=64)
    units: Literal["mm"]
    coordinate_system: CoordinateSystem
    id: CanonicalId
    name: str = Field(min_length=1, max_length=120)
    rooms: list[Room] = Field(min_length=1)
    walls: list[Wall]
    furniture: list[Furniture]
    metadata: PlanMetadata | None = None

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        room_ids = [room.id for room in self.rooms]
        wall_ids = [wall.id for wall in self.walls]
        furniture_ids = [furniture.id for furniture in self.furniture]
        opening_ids = [opening.id for wall in self.walls for opening in wall.openings]

        for label, values in (
            ("habitaciones", room_ids),
            ("muros", wall_ids),
            ("muebles", furniture_ids),
            ("huecos", opening_ids),
        ):
            if len(values) != len(set(values)):
                raise ValueError(f"hay ids duplicados en {label}")

        room_map = {room.id: room for room in self.rooms}

        for wall in self.walls:
            for opening in wall.openings:
                if opening.room_id is not None and opening.room_id not in room_map:
                    raise ValueError(f"el hueco {opening.id} referencia una habitación inexistente")

        for furniture in self.furniture:
            room = room_map.get(furniture.room_id)
            if room is None:
                raise ValueError(f"el mueble {furniture.id} referencia una habitación inexistente")
            if furniture.height_mm > room.ceiling_height_mm:
                raise ValueError(f"el mueble {furniture.id} supera la altura de la habitación")

        return self
