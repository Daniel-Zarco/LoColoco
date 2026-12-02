from typing import Literal, Self

from locoloco_domain.common import CanonicalId, PositiveMm, to_camel
from locoloco_domain.plan import PlanDocument, Pose, RotationDeg
from locoloco_geometry.models import GeometryConfig, GeometryReport
from pydantic import BaseModel, ConfigDict, Field, model_validator

CandidateMode = Literal["redistribute", "swap"]
CandidateAnchor = Literal["original", "wall", "corner", "center", "grid"]
DiagnosticSeverity = Literal["hard", "quality"]
SolverStatus = Literal["complete", "partial", "infeasible"]
SolverReason = Literal[
    "OK",
    "NO_DIVERSE_SOLUTIONS",
    "TIMEOUT",
    "INFEASIBLE",
    "NO_CANDIDATES",
    "INVALID_SOLUTION",
    "SOLVER_ERROR",
]
MoveType = Literal["stay", "move", "swap"]
DEFAULT_ROTATIONS: tuple[RotationDeg, ...] = (0, 90, 180, 270)


class SolverModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        frozen=True,
    )


class CandidateLimits(SolverModel):
    max_rooms: int = Field(default=10, ge=1)
    max_items: int = Field(default=50, ge=1)
    max_candidates_per_item: int = Field(default=80, ge=1)
    max_total_candidates: int = Field(default=4_000, ge=1)
    max_conflict_pairs: int = Field(default=2_000_000, ge=0)
    max_rejections_per_item: int = Field(default=20, ge=0)


class CandidateOptions(SolverModel):
    room_ids: list[CanonicalId] = Field(min_length=1, max_length=2)
    mode: CandidateMode = "redistribute"
    rotations: list[RotationDeg] = Field(default_factory=lambda: list(DEFAULT_ROTATIONS))
    wall_step_mm: int = Field(default=100, ge=10)
    grid_step_mm: int = Field(default=500, ge=50)
    snap_mm: int = Field(default=10, ge=1)
    preserve_room_function: bool = True
    limits: CandidateLimits = Field(default_factory=CandidateLimits)
    geometry_config: GeometryConfig = Field(default_factory=GeometryConfig)

    @model_validator(mode="after")
    def validate_options(self) -> Self:
        if len(self.room_ids) != len(set(self.room_ids)):
            raise ValueError("las habitaciones seleccionadas no pueden repetirse")
        if self.mode == "swap" and len(self.room_ids) != 2:
            raise ValueError("el modo swap requiere exactamente dos habitaciones")
        if not self.rotations:
            raise ValueError("debe permitirse al menos una rotación")
        if len(self.rotations) != len(set(self.rotations)):
            raise ValueError("las rotaciones permitidas no pueden repetirse")
        return self


class CandidateDiagnostic(SolverModel):
    code: str = Field(min_length=1)
    severity: DiagnosticSeverity
    message: str = Field(min_length=1)
    furniture_id: str | None = None
    room_id: str | None = None
    measured: float | None = None
    limit: float | None = None
    unit: str | None = None


class Candidate(SolverModel):
    id: CanonicalId
    furniture_id: CanonicalId
    catalog_id: CanonicalId
    source_room_id: CanonicalId
    room_id: CanonicalId
    label: str = Field(min_length=1, max_length=120)
    pose: Pose
    height_mm: PositiveMm
    anchor: CandidateAnchor
    anchor_id: str | None = None
    quality_codes: list[str] = Field(default_factory=list)
    quality_score: int = Field(ge=0, le=100)
    circulation_score: int = Field(ge=0, le=100)
    free_space_score: int = Field(ge=0, le=100)
    functionality_score: int = Field(ge=0, le=100)
    visual_balance_score: int = Field(ge=0, le=100)
    objective_score: int = Field(ge=0, le=1000)


class RejectedCandidate(SolverModel):
    furniture_id: CanonicalId
    source_room_id: CanonicalId
    target_room_id: CanonicalId
    pose: Pose
    anchor: CandidateAnchor
    anchor_id: str | None = None
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    measured: float | None = None
    limit: float | None = None
    unit: str | None = None


class CandidateConflict(SolverModel):
    first_candidate_id: CanonicalId
    second_candidate_id: CanonicalId
    first_furniture_id: CanonicalId
    second_furniture_id: CanonicalId
    room_id: CanonicalId
    overlap_mm2: float = Field(ge=0)


class CandidateStats(SolverModel):
    plan_rooms: int = Field(ge=0)
    plan_furniture: int = Field(ge=0)
    selected_rooms: int = Field(ge=0)
    selected_items: int = Field(ge=0)
    locked_items: int = Field(ge=0)
    items_with_candidates: int = Field(ge=0)
    candidate_count: int = Field(ge=0)
    conflict_count: int = Field(ge=0)
    rejected_count: int = Field(ge=0)
    pruned_count: int = Field(ge=0)


class CandidateSet(SolverModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    plan_id: CanonicalId
    structure_hash: str = Field(min_length=64, max_length=64)
    mode: CandidateMode
    room_ids: list[CanonicalId]
    options: CandidateOptions
    candidates: list[Candidate]
    candidates_by_furniture: dict[str, list[str]]
    conflicts: list[CandidateConflict]
    rejected: list[RejectedCandidate]
    rejection_counts: dict[str, int]
    quality_counts: dict[str, int]
    diagnostics: list[CandidateDiagnostic]
    stats: CandidateStats
    graph_complete: bool
    ready_for_solver: bool


class ScoringWeights(SolverModel):
    circulation: float = Field(default=0.35, ge=0, le=1)
    free_space: float = Field(default=0.30, ge=0, le=1)
    functionality: float = Field(default=0.25, ge=0, le=1)
    visual_balance: float = Field(default=0.10, ge=0, le=1)

    @model_validator(mode="after")
    def validate_sum(self) -> Self:
        if (
            abs(self.circulation + self.free_space + self.functionality + self.visual_balance - 1)
            > 1e-9
        ):
            raise ValueError("los pesos de scoring deben sumar 1")
        return self


class AlternativeScore(SolverModel):
    circulation: float = Field(ge=0, le=100)
    free_space: float = Field(ge=0, le=100)
    functionality: float = Field(ge=0, le=100)
    visual_balance: float = Field(ge=0, le=100)
    total: float = Field(ge=0, le=100)
    weights: ScoringWeights = Field(default_factory=ScoringWeights)
    soft_violation_codes: list[str] = Field(default_factory=list)


class SolverOptions(SolverModel):
    candidates: CandidateOptions
    alternatives: int = Field(default=3, ge=1, le=3)
    min_diversity_mm: int = Field(default=300, gt=0)
    time_limit_seconds: float = Field(default=10.0, gt=0, le=120)
    random_seed: int = Field(default=0, ge=0)
    # A geometrically valid assignment can still fail the independent validator
    # (for example, a narrow aisle). Retry enough times to find the next valid
    # assignment instead of declaring a feasible case impossible.
    max_validation_retries: int = Field(default=32, ge=0, le=50)


class Move(SolverModel):
    furniture_id: CanonicalId
    move_type: MoveType
    from_room_id: CanonicalId
    to_room_id: CanonicalId
    from_pose: Pose
    to_pose: Pose


class Alternative(SolverModel):
    id: CanonicalId
    score: AlternativeScore
    plan: PlanDocument
    moves: list[Move]
    validation: GeometryReport
    objective_value: int = Field(ge=0)
    diversity_from_previous_mm: float | None = Field(default=None, ge=0)


class SolverDiagnostic(SolverModel):
    code: str = Field(min_length=1)
    severity: DiagnosticSeverity
    message: str = Field(min_length=1)
    suggestion: str | None = None
    furniture_id: str | None = None
    room_id: str | None = None


class SolverStats(SolverModel):
    plan_rooms: int = Field(ge=0)
    plan_furniture: int = Field(ge=0)
    selected_rooms: int = Field(ge=0)
    selected_items: int = Field(ge=0)
    candidate_count: int = Field(ge=0)
    conflict_count: int = Field(ge=0)
    alternatives_generated: int = Field(ge=0)
    validation_retries: int = Field(ge=0)


class SolverResult(SolverModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    plan_id: CanonicalId
    structure_hash: str = Field(min_length=64, max_length=64)
    mode: CandidateMode
    status: SolverStatus
    reason: SolverReason
    options: SolverOptions
    alternatives: list[Alternative]
    diagnostics: list[SolverDiagnostic]
    stats: SolverStats
    elapsed_ms: float | None = Field(default=None, ge=0)
