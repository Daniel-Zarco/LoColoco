from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[UUID | None] = mapped_column(Uuid)
    is_test: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    plans: Mapped[list["Plan"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_ref: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    project: Mapped[Project] = relationship(back_populates="plans")
    versions: Mapped[list["PlanVersion"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("project_id", "canonical_id"),
        CheckConstraint(
            "source_type IN ('json', 'editor', 'manual', 'dxf', 'vision')",
            name="source_type_valid",
        ),
    )


class PlanVersion(Base):
    __tablename__ = "plan_versions"
    __table_args__ = (UniqueConstraint("plan_id", "version_no"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    plan_id: Mapped[UUID] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("plan_versions.id", ondelete="RESTRICT")
    )
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False)
    catalog_version: Mapped[str] = mapped_column(String(64), nullable=False)
    coordinate_system: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="local")
    note: Mapped[str | None] = mapped_column(Text)
    plan_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB)

    plan: Mapped[Plan] = relationship(back_populates="versions")
    rooms: Mapped[list["Room"]] = relationship(
        back_populates="plan_version", cascade="all, delete-orphan"
    )
    walls: Mapped[list["Wall"]] = relationship(
        back_populates="plan_version", cascade="all, delete-orphan"
    )
    furniture: Mapped[list["FurnitureInstance"]] = relationship(
        back_populates="plan_version", cascade="all, delete-orphan"
    )


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("plan_version_id", "canonical_id"),
        CheckConstraint("area_mm2 > 0", name="area_positive"),
        CheckConstraint("ceiling_height_mm > 0", name="ceiling_positive"),
        CheckConstraint(
            "room_type IN ('living_room', 'bedroom', 'kitchen', 'bathroom', 'office', "
            "'dining', 'hallway', 'storage', 'other')",
            name="room_type_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    plan_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("plan_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    room_type: Mapped[str] = mapped_column(String(32), nullable=False)
    polygon_mm: Mapped[list[list[int]]] = mapped_column(JSONB, nullable=False)
    area_mm2: Mapped[int] = mapped_column(BigInteger, nullable=False)
    centroid_mm: Mapped[list[int]] = mapped_column(JSONB, nullable=False)
    ceiling_height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)

    plan_version: Mapped[PlanVersion] = relationship(back_populates="rooms")


class Wall(Base):
    __tablename__ = "walls"
    __table_args__ = (
        UniqueConstraint("plan_version_id", "canonical_id"),
        CheckConstraint("thickness_mm > 0", name="thickness_positive"),
        CheckConstraint("height_mm > 0", name="height_positive"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    plan_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("plan_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_id: Mapped[str] = mapped_column(String(128), nullable=False)
    start_x_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    start_y_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    end_x_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    end_y_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    thickness_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    load_bearing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)

    plan_version: Mapped[PlanVersion] = relationship(back_populates="walls")
    openings: Mapped[list["Opening"]] = relationship(
        back_populates="wall", cascade="all, delete-orphan", order_by="Opening.ordinal"
    )


class Opening(Base):
    __tablename__ = "openings"
    __table_args__ = (
        UniqueConstraint("wall_id", "canonical_id"),
        CheckConstraint("offset_mm >= 0", name="offset_non_negative"),
        CheckConstraint("width_mm > 0", name="width_positive"),
        CheckConstraint("height_mm > 0", name="height_positive"),
        CheckConstraint(
            "kind IN ('door', 'window', 'passage')",
            name="kind_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    wall_id: Mapped[UUID] = mapped_column(
        ForeignKey("walls.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_id: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    offset_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    width_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    sill_mm: Mapped[int | None] = mapped_column(Integer)
    room_id: Mapped[UUID | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"))
    swing: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)

    wall: Mapped[Wall] = relationship(back_populates="openings")
    room: Mapped[Room | None] = relationship()


class FurnitureCatalog(Base):
    __tablename__ = "furniture_catalog"
    __table_args__ = (
        CheckConstraint("default_width_mm > 0", name="width_positive"),
        CheckConstraint("default_depth_mm > 0", name="depth_positive"),
        CheckConstraint("default_height_mm > 0", name="height_positive"),
        CheckConstraint(
            "wall_affinity IN ('none', 'back', 'side')",
            name="wall_affinity_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    code: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    room_types: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    default_width_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    default_depth_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    default_height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    wall_affinity: Mapped[str] = mapped_column(String(16), nullable=False)
    clearance: Mapped[dict[str, int]] = mapped_column(JSONB, nullable=False)
    stackable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    meta: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    catalog_version: Mapped[str] = mapped_column(String(64), nullable=False)


class FurnitureInstance(Base):
    __tablename__ = "furniture_instances"
    __table_args__ = (
        UniqueConstraint("plan_version_id", "canonical_id"),
        CheckConstraint("width_mm > 0", name="width_positive"),
        CheckConstraint("depth_mm > 0", name="depth_positive"),
        CheckConstraint("height_mm > 0", name="height_positive"),
        CheckConstraint(
            "rotation_deg IN (0, 90, 180, 270)",
            name="rotation_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    plan_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("plan_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_id: Mapped[str] = mapped_column(String(128), nullable=False)
    room_id: Mapped[UUID] = mapped_column(
        ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    catalog_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("furniture_catalog.id", ondelete="RESTRICT")
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    center_x_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    center_y_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    width_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    depth_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    rotation_deg: Mapped[int] = mapped_column(Integer, nullable=False)
    locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    clearance: Mapped[dict[str, int]] = mapped_column(JSONB, nullable=False)
    group_key: Mapped[str | None] = mapped_column(String(128))
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)

    plan_version: Mapped[PlanVersion] = relationship(back_populates="furniture")
    room: Mapped[Room] = relationship()
    catalog: Mapped[FurnitureCatalog | None] = relationship()


class Redistribution(Base):
    __tablename__ = "redistributions"
    __table_args__ = (
        CheckConstraint(
            "mode IN ('redistribute', 'swap')",
            name="mode_valid",
        ),
        CheckConstraint(
            "cardinality(room_ids) BETWEEN 1 AND 2",
            name="room_ids_cardinality",
        ),
        CheckConstraint(
            "result_status IS NULL OR result_status IN ('complete', 'partial', 'infeasible')",
            name="result_status_valid",
        ),
        CheckConstraint(
            "request_hash IS NULL OR length(request_hash) = 64",
            name="request_hash_length",
        ),
        Index(
            "ix_redistributions_plan_version_created",
            "plan_version_id",
            "created_at",
        ),
        Index(
            "uq_redistributions_idempotency_key",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    plan_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("plan_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    room_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid), nullable=False)
    options: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    result_status: Mapped[str | None] = mapped_column(String(16))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    request_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint("type IN ('redistribution')", name="type_valid"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')",
            name="status_valid",
        ),
        CheckConstraint("progress BETWEEN 0 AND 100", name="progress_range"),
        CheckConstraint("attempts BETWEEN 0 AND 2", name="attempts_range"),
        Index(
            "ix_jobs_queued_available",
            "available_at",
            postgresql_where=text("status = 'queued'"),
        ),
        Index("ix_jobs_ref_id", "ref_id"),
        Index("ix_jobs_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    ref_id: Mapped[UUID] = mapped_column(
        ForeignKey("redistributions.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    progress: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(128))
    last_error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class Alternative(Base):
    __tablename__ = "alternatives"
    __table_args__ = (
        UniqueConstraint("redistribution_id", "rank"),
        CheckConstraint("rank >= 1", name="rank_positive"),
        CheckConstraint("score >= 0 AND score <= 100", name="score_range"),
        CheckConstraint(
            "status IN ('proposed', 'accepted', 'rejected')",
            name="status_valid",
        ),
        Index("ix_alternatives_redistribution_rank", "redistribution_id", "rank"),
        Index("ix_alternatives_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    redistribution_id: Mapped[UUID] = mapped_column(
        ForeignKey("redistributions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    score_breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="proposed")
    proposed_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    validation_report: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    solver_stats: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class AlternativeMove(Base):
    __tablename__ = "alternative_moves"
    __table_args__ = (
        UniqueConstraint("alternative_id", "furniture_instance_id"),
        CheckConstraint(
            "move_type IN ('stay', 'move', 'swap')",
            name="move_type_valid",
        ),
        Index("ix_alternative_moves_alternative", "alternative_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    alternative_id: Mapped[UUID] = mapped_column(
        ForeignKey("alternatives.id", ondelete="CASCADE"),
        nullable=False,
    )
    furniture_instance_id: Mapped[UUID] = mapped_column(
        ForeignKey("furniture_instances.id", ondelete="RESTRICT"),
        nullable=False,
    )
    move_type: Mapped[str] = mapped_column(String(16), nullable=False)
    from_room_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    to_room_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    from_pose: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    to_pose: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


Index("ix_plan_versions_plan_version", PlanVersion.plan_id, PlanVersion.version_no)
Index("ix_rooms_plan_version_ordinal", Room.plan_version_id, Room.ordinal)
Index("ix_walls_plan_version_ordinal", Wall.plan_version_id, Wall.ordinal)
Index(
    "ix_furniture_plan_version_ordinal",
    FurnitureInstance.plan_version_id,
    FurnitureInstance.ordinal,
)
Index("ix_openings_wall_ordinal", Opening.wall_id, Opening.ordinal)
