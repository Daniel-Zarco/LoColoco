from datetime import UTC, datetime
from uuid import UUID

from locoloco_domain.canonical import content_hash, structure_hash
from locoloco_domain.catalog import Catalog
from locoloco_domain.entities import PlanEntity, PlanVersionEntity, ProjectEntity
from locoloco_domain.errors import CatalogError, ConflictError, NotFoundError
from locoloco_domain.ids import uuid7
from locoloco_domain.plan import PlanDocument
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from locoloco_persistence.models import (
    FurnitureCatalog,
    FurnitureInstance,
    Opening,
    Plan,
    PlanVersion,
    Project,
    Room,
    Wall,
)


def _now() -> datetime:
    return datetime.now(UTC)


def _plan_metadata(plan: PlanDocument) -> dict[str, object] | None:
    if plan.metadata is None:
        return None
    return plan.metadata.model_dump(by_alias=True, exclude_none=True)


class ProjectRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        name: str,
        description: str | None = None,
        owner_id: UUID | None = None,
    ) -> ProjectEntity:
        now = _now()
        project = Project(
            id=uuid7(),
            name=name.strip(),
            description=description,
            owner_id=owner_id,
            created_at=now,
            updated_at=now,
        )
        self.session.add(project)
        self.session.flush()
        return ProjectEntity.model_validate(project)

    def get(self, project_id: UUID) -> ProjectEntity | None:
        project = self.session.get(Project, project_id)
        if project is None:
            return None
        return ProjectEntity.model_validate(project)

    def get_for_owner(self, project_id: UUID, owner_id: UUID) -> ProjectEntity | None:
        project = self.session.execute(
            select(Project).where(Project.id == project_id, Project.owner_id == owner_id)
        ).scalar_one_or_none()
        return ProjectEntity.model_validate(project) if project is not None else None

    def list_all(self) -> list[ProjectEntity]:
        projects = self.session.execute(select(Project).order_by(Project.created_at)).scalars()
        return [ProjectEntity.model_validate(project) for project in projects]

    def list_for_owner(self, owner_id: UUID) -> list[ProjectEntity]:
        projects = self.session.execute(
            select(Project).where(Project.owner_id == owner_id).order_by(Project.created_at)
        ).scalars()
        return [ProjectEntity.model_validate(project) for project in projects]

    def find_template(self) -> Project | None:
        return self.session.execute(
            select(Project).where(Project.owner_id.is_(None)).order_by(Project.created_at).limit(1)
        ).scalar_one_or_none()


class CatalogRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def ensure(self, catalog: Catalog) -> dict[str, UUID]:
        existing = {
            item.code: item for item in self.session.execute(select(FurnitureCatalog)).scalars()
        }
        identifiers: dict[str, UUID] = {}

        for item in catalog.items:
            clearance = item.clearance.model_dump(by_alias=True, exclude_none=True)
            row = existing.get(item.code)
            if row is None:
                row = FurnitureCatalog(
                    id=uuid7(),
                    code=item.code,
                    name=item.name,
                    category=item.category,
                    room_types=list(item.room_types),
                    default_width_mm=item.default_width_mm,
                    default_depth_mm=item.default_depth_mm,
                    default_height_mm=item.default_height_mm,
                    wall_affinity=item.wall_affinity,
                    clearance=clearance,
                    stackable=item.stackable,
                    meta=item.metadata,
                    catalog_version=catalog.catalog_version,
                )
                self.session.add(row)
            else:
                row.name = item.name
                row.category = item.category
                row.room_types = list(item.room_types)
                row.default_width_mm = item.default_width_mm
                row.default_depth_mm = item.default_depth_mm
                row.default_height_mm = item.default_height_mm
                row.wall_affinity = item.wall_affinity
                row.clearance = clearance
                row.stackable = item.stackable
                row.meta = item.metadata
                row.catalog_version = catalog.catalog_version
            identifiers[item.code] = row.id

        self.session.flush()
        return identifiers


class PlanRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _plan_or_error(self, plan_id: UUID) -> Plan:
        plan = self.session.get(Plan, plan_id)
        if plan is None:
            raise NotFoundError(f"no existe el plano {plan_id}")
        return plan

    def _version_or_error(self, version_id: UUID) -> PlanVersion:
        version = self.session.get(PlanVersion, version_id)
        if version is None:
            raise NotFoundError(f"no existe la versión {version_id}")
        return version

    def _head(self, plan_id: UUID) -> PlanVersion | None:
        return self.session.execute(
            select(PlanVersion)
            .where(PlanVersion.plan_id == plan_id)
            .order_by(PlanVersion.version_no.desc())
            .limit(1)
        ).scalar_one_or_none()

    def create_import(
        self,
        project_id: UUID,
        plan: PlanDocument,
        catalog_map: dict[str, UUID],
        source_type: str = "json",
        note: str | None = None,
    ) -> tuple[PlanEntity, PlanVersionEntity]:
        project = self.session.get(Project, project_id)
        if project is None:
            raise NotFoundError(f"no existe el proyecto {project_id}")

        duplicate = self.session.execute(
            select(Plan.id).where(
                Plan.project_id == project_id,
                Plan.canonical_id == plan.id,
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            raise ConflictError(f"el plano {plan.id} ya existe en el proyecto")

        now = _now()
        plan_id = uuid7()
        version_id = uuid7()
        plan_hash = content_hash(plan)

        plan_row = Plan(
            id=plan_id,
            project_id=project_id,
            canonical_id=plan.id,
            name=plan.name,
            source_type=source_type,
            source_ref=plan_hash,
            created_at=now,
        )
        version_row = PlanVersion(
            id=version_id,
            plan_id=plan_id,
            version_no=1,
            parent_version_id=None,
            schema_version=plan.schema_version,
            catalog_version=plan.catalog_version,
            coordinate_system=plan.coordinate_system.model_dump(by_alias=True, exclude_none=True),
            content_hash=plan_hash,
            created_at=now,
            created_by="local",
            note=note,
            plan_metadata=_plan_metadata(plan),
        )
        self.session.add_all([plan_row, version_row])
        self._add_snapshot(version_id, plan, catalog_map)
        self.session.flush()

        return (
            PlanEntity.model_validate(plan_row),
            PlanVersionEntity.model_validate(version_row),
        )

    def _add_snapshot(
        self,
        version_id: UUID,
        plan: PlanDocument,
        catalog_map: dict[str, UUID],
    ) -> None:
        room_ids: dict[str, UUID] = {}
        rooms: list[Room] = []
        for ordinal, room in enumerate(plan.rooms):
            room_row = Room(
                id=uuid7(),
                plan_version_id=version_id,
                canonical_id=room.id,
                name=room.name,
                room_type=room.type,
                polygon_mm=room.polygon_mm,
                area_mm2=room.area_mm2,
                centroid_mm=room.centroid_mm,
                ceiling_height_mm=room.ceiling_height_mm,
                ordinal=ordinal,
            )
            room_ids[room.id] = room_row.id
            rooms.append(room_row)
        self.session.add_all(rooms)

        walls: list[Wall] = []
        openings: list[Opening] = []
        for wall_ordinal, wall in enumerate(plan.walls):
            wall_row = Wall(
                id=uuid7(),
                plan_version_id=version_id,
                canonical_id=wall.id,
                start_x_mm=wall.start_mm[0],
                start_y_mm=wall.start_mm[1],
                end_x_mm=wall.end_mm[0],
                end_y_mm=wall.end_mm[1],
                thickness_mm=wall.thickness_mm,
                height_mm=wall.height_mm,
                load_bearing=wall.load_bearing,
                ordinal=wall_ordinal,
            )
            walls.append(wall_row)
            for opening_ordinal, opening in enumerate(wall.openings):
                openings.append(
                    Opening(
                        id=uuid7(),
                        wall_id=wall_row.id,
                        canonical_id=opening.id,
                        kind=opening.kind,
                        offset_mm=opening.offset_mm,
                        width_mm=opening.width_mm,
                        height_mm=opening.height_mm,
                        sill_mm=opening.sill_mm,
                        room_id=(
                            room_ids[opening.room_id] if opening.room_id is not None else None
                        ),
                        swing=(
                            opening.swing.model_dump(by_alias=True, exclude_none=True)
                            if opening.swing is not None
                            else None
                        ),
                        ordinal=opening_ordinal,
                    )
                )
        self.session.add_all(walls)
        self.session.add_all(openings)

        furniture: list[FurnitureInstance] = []
        for ordinal, item in enumerate(plan.furniture):
            catalog_id = catalog_map.get(item.catalog_id)
            if catalog_id is None:
                raise CatalogError(f"el catálogo no contiene {item.catalog_id}")
            room_id = room_ids.get(item.room_id)
            if room_id is None:
                raise CatalogError(f"no existe la habitación {item.room_id}")
            furniture.append(
                FurnitureInstance(
                    id=uuid7(),
                    plan_version_id=version_id,
                    canonical_id=item.id,
                    room_id=room_id,
                    catalog_id=catalog_id,
                    label=item.label,
                    center_x_mm=item.pose.center_mm[0],
                    center_y_mm=item.pose.center_mm[1],
                    width_mm=item.pose.width_mm,
                    depth_mm=item.pose.depth_mm,
                    height_mm=item.height_mm,
                    rotation_deg=item.pose.rotation_deg,
                    locked=item.locked,
                    clearance=item.clearance_mm.model_dump(by_alias=True, exclude_none=True),
                    group_key=item.group_key,
                    tags=list(item.tags),
                    ordinal=ordinal,
                )
            )
        self.session.add_all(furniture)

    def lock_plan(self, plan_id: UUID) -> PlanEntity:
        plan = self.session.execute(
            select(Plan).where(Plan.id == plan_id).with_for_update()
        ).scalar_one_or_none()
        if plan is None:
            raise NotFoundError(f"no existe el plano {plan_id}")
        return PlanEntity.model_validate(plan)

    def room_id_map(self, version_id: UUID) -> dict[str, UUID]:
        rooms = self.session.execute(
            select(Room).where(Room.plan_version_id == version_id)
        ).scalars()
        return {room.canonical_id: room.id for room in rooms}

    def furniture_id_map(self, version_id: UUID) -> dict[str, UUID]:
        furniture = self.session.execute(
            select(FurnitureInstance).where(FurnitureInstance.plan_version_id == version_id)
        ).scalars()
        return {item.canonical_id: item.id for item in furniture}

    def furniture_lock_map(self, version_id: UUID) -> dict[str, bool]:
        furniture = self.session.execute(
            select(FurnitureInstance).where(FurnitureInstance.plan_version_id == version_id)
        ).scalars()
        return {item.canonical_id: item.locked for item in furniture}

    def resolve_room_ids(
        self,
        version_id: UUID,
        identifiers: list[str],
    ) -> tuple[dict[str, UUID], list[str]]:
        rooms = list(
            self.session.execute(select(Room).where(Room.plan_version_id == version_id)).scalars()
        )
        by_canonical = {room.canonical_id: room.id for room in rooms}
        by_uuid = {str(room.id): room.id for room in rooms}
        resolved: dict[str, UUID] = {}
        missing: list[str] = []
        for identifier in identifiers:
            room_id = by_canonical.get(identifier) or by_uuid.get(identifier)
            if room_id is None:
                missing.append(identifier)
            else:
                resolved[identifier] = room_id
        return resolved, missing

    def resolve_furniture_ids(
        self,
        version_id: UUID,
        identifiers: list[str],
    ) -> tuple[dict[str, UUID], list[str]]:
        furniture = list(
            self.session.execute(
                select(FurnitureInstance).where(FurnitureInstance.plan_version_id == version_id)
            ).scalars()
        )
        by_canonical = {item.canonical_id: item.id for item in furniture}
        by_uuid = {str(item.id): item.id for item in furniture}
        resolved: dict[str, UUID] = {}
        missing: list[str] = []
        for identifier in identifiers:
            furniture_id = by_canonical.get(identifier) or by_uuid.get(identifier)
            if furniture_id is None:
                missing.append(identifier)
            else:
                resolved[identifier] = furniture_id
        return resolved, missing

    def get_plan(self, plan_id: UUID) -> PlanEntity:
        return PlanEntity.model_validate(self._plan_or_error(plan_id))

    def get_head(self, plan_id: UUID) -> PlanVersionEntity | None:
        self._plan_or_error(plan_id)
        head = self._head(plan_id)
        return PlanVersionEntity.model_validate(head) if head is not None else None

    def list_for_project(self, project_id: UUID) -> list[PlanEntity]:
        plans = self.session.execute(
            select(Plan).where(Plan.project_id == project_id).order_by(Plan.created_at)
        ).scalars()
        return [PlanEntity.model_validate(plan) for plan in plans]

    def list_versions(self, plan_id: UUID) -> list[PlanVersionEntity]:
        self._plan_or_error(plan_id)
        versions = self.session.execute(
            select(PlanVersion)
            .where(PlanVersion.plan_id == plan_id)
            .order_by(PlanVersion.version_no)
        ).scalars()
        return [PlanVersionEntity.model_validate(version) for version in versions]

    def get_version(self, version_id: UUID) -> PlanVersionEntity:
        return PlanVersionEntity.model_validate(self._version_or_error(version_id))

    def get_document(self, version_id: UUID) -> PlanDocument:
        version = self.session.execute(
            select(PlanVersion)
            .where(PlanVersion.id == version_id)
            .options(
                selectinload(PlanVersion.plan),
                selectinload(PlanVersion.rooms),
                selectinload(PlanVersion.walls).selectinload(Wall.openings),
                selectinload(PlanVersion.furniture).selectinload(FurnitureInstance.catalog),
            )
        ).scalar_one_or_none()
        if version is None:
            raise NotFoundError(f"no existe la versión {version_id}")

        room_ids = {room.id: room.canonical_id for room in version.rooms}
        rooms = [
            {
                "id": room.canonical_id,
                "name": room.name,
                "type": room.room_type,
                "polygon_mm": room.polygon_mm,
                "ceiling_height_mm": room.ceiling_height_mm,
            }
            for room in sorted(version.rooms, key=lambda item: item.canonical_id)
        ]
        walls = []
        for wall in sorted(version.walls, key=lambda item: item.canonical_id):
            walls.append(
                {
                    "id": wall.canonical_id,
                    "start_mm": [wall.start_x_mm, wall.start_y_mm],
                    "end_mm": [wall.end_x_mm, wall.end_y_mm],
                    "thickness_mm": wall.thickness_mm,
                    "height_mm": wall.height_mm,
                    "load_bearing": wall.load_bearing,
                    "openings": [
                        {
                            "id": opening.canonical_id,
                            "kind": opening.kind,
                            "offset_mm": opening.offset_mm,
                            "width_mm": opening.width_mm,
                            "height_mm": opening.height_mm,
                            "sill_mm": opening.sill_mm,
                            "room_id": (
                                room_ids.get(opening.room_id)
                                if opening.room_id is not None
                                else None
                            ),
                            "swing": opening.swing,
                        }
                        for opening in sorted(wall.openings, key=lambda item: item.canonical_id)
                    ],
                }
            )

        furniture = []
        for item in sorted(version.furniture, key=lambda entry: entry.canonical_id):
            if item.catalog is None:
                raise CatalogError(f"el mueble {item.canonical_id} no tiene catálogo")
            furniture.append(
                {
                    "id": item.canonical_id,
                    "catalog_id": item.catalog.code,
                    "room_id": room_ids[item.room_id],
                    "label": item.label,
                    "pose": {
                        "center_mm": [item.center_x_mm, item.center_y_mm],
                        "width_mm": item.width_mm,
                        "depth_mm": item.depth_mm,
                        "rotation_deg": item.rotation_deg,
                    },
                    "height_mm": item.height_mm,
                    "locked": item.locked,
                    "clearance_mm": item.clearance,
                    "group_key": item.group_key,
                    "tags": item.tags,
                }
            )

        return PlanDocument.model_validate(
            {
                "schema_version": version.schema_version,
                "catalog_version": version.catalog_version,
                "units": "mm",
                "coordinate_system": version.coordinate_system,
                "id": version.plan.canonical_id,
                "name": version.plan.name,
                "rooms": rooms,
                "walls": walls,
                "furniture": furniture,
                "metadata": version.plan_metadata,
            }
        )

    def create_child_version(
        self,
        plan_id: UUID,
        base_version_id: UUID,
        plan: PlanDocument,
        catalog_map: dict[str, UUID],
        note: str | None = None,
    ) -> tuple[PlanVersionEntity, bool]:
        plan_row = self._plan_or_error(plan_id)
        head = self._head(plan_id)
        if head is None:
            raise NotFoundError(f"el plano {plan_id} no tiene versiones")

        base = self._version_or_error(base_version_id)
        if base.plan_id != plan_id:
            raise ConflictError("la versión base no pertenece al plano")
        if head.id != base.id:
            raise ConflictError("la versión base no es la cabeza actual del plano")

        if plan.id != plan_row.canonical_id or plan.name != plan_row.name:
            raise ConflictError("el id y el nombre del plano son inmutables")

        base_document = self.get_document(base.id)
        if structure_hash(plan) != structure_hash(base_document):
            raise ConflictError("la estructura del plano es inmutable; solo pueden cambiar muebles")

        incoming_hash = content_hash(plan)
        if incoming_hash == base.content_hash:
            return PlanVersionEntity.model_validate(base), False

        now = _now()
        version_row = PlanVersion(
            id=uuid7(),
            plan_id=plan_id,
            version_no=base.version_no + 1,
            parent_version_id=base.id,
            schema_version=plan.schema_version,
            catalog_version=plan.catalog_version,
            coordinate_system=plan.coordinate_system.model_dump(by_alias=True, exclude_none=True),
            content_hash=incoming_hash,
            created_at=now,
            created_by="local",
            note=note,
            plan_metadata=_plan_metadata(plan),
        )
        self.session.add(version_row)
        self._add_snapshot(version_row.id, plan, catalog_map)
        self.session.flush()
        return PlanVersionEntity.model_validate(version_row), True
