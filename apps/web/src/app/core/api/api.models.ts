import type { PlanDocument, Pose, RotationDeg } from '../../features/plan-editor/plan.models';

export type JobStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';
export type ResultStatus = 'complete' | 'partial' | 'infeasible';
export type AlternativeStatus = 'proposed' | 'accepted' | 'rejected';
export type MoveType = 'stay' | 'move' | 'swap';
export type RedistributionMode = 'redistribute' | 'swap';

export interface ProjectDto {
  id: string;
  name: string;
  description: string | null;
  isTest?: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface PlanDto {
  id: string;
  projectId: string;
  canonicalId: string;
  name: string;
  sourceType: string;
  sourceRef: string | null;
  createdAt: string;
}

export interface PlanVersionDto {
  id: string;
  planId: string;
  versionNo: number;
  parentVersionId: string | null;
  schemaVersion: string;
  catalogVersion: string;
  contentHash: string;
  createdAt: string;
  createdBy: string;
  note: string | null;
}

export interface ProjectDetailDto {
  project: ProjectDto;
  plans: PlanDto[];
}

export interface PlanDetailDto {
  plan: PlanDto;
  headVersion: PlanVersionDto | null;
}

export interface ImportResponseDto {
  plan: PlanDto;
  version: PlanVersionDto;
  validation: Record<string, unknown>;
}

export interface VersionSaveResponseDto {
  version: PlanVersionDto;
  created: boolean;
  validation: Record<string, unknown>;
}

export interface PlanLimitsDto {
  maxRoomsPerPlan: number;
  maxFurniturePerPlan: number;
}

export interface MetaDto {
  schemaVersion: string;
  catalogVersion: string;
  catalogItems: number;
  limits: PlanLimitsDto;
  scoring: Record<string, number>;
  diversity: { minDiversityMm: number };
  environment: string;
  apiVersion: string;
}

export interface GenerationOptionsDto {
  alternatives: number;
  profile: 'balanced';
  allowRotationDeg: RotationDeg[];
  minAisleMm: number;
  doorClearanceMm: number;
  minDiversityMm: number;
  keepItemsInRoom: boolean;
  preserveRoomFunction: boolean;
  maxSolveSeconds: number;
  seed: number;
}

export interface RedistributionCreateDto {
  planVersionId: string;
  mode: RedistributionMode;
  roomIds: string[];
  lockedFurnitureIds: string[];
  options: GenerationOptionsDto;
}

export interface RedistributionCreateResponseDto {
  jobId: string;
  redistributionId: string;
  status: JobStatus;
  pollAfterMs: number;
}

export interface RedistributionStateDto {
  id: string;
  jobId: string;
  planVersionId: string;
  mode: RedistributionMode;
  roomIds: string[];
  lockedFurnitureIds: string[];
  options: GenerationOptionsDto;
  status: JobStatus;
  progress: number;
  attempts: number;
  resultStatus: ResultStatus | null;
  errorCode: string | null;
  errorDetail: Record<string, unknown> | null;
  lastError: Record<string, unknown> | null;
  createdAt: string;
  startedAt: string | null;
  finishedAt: string | null;
  updatedAt: string;
}

export interface ScoreComponentDto {
  raw: number;
  weight: number;
  weighted: number;
}

export interface ScoreBreakdownDto {
  circulation: ScoreComponentDto;
  freeSpace: ScoreComponentDto;
  functionality: ScoreComponentDto;
  visualBalance: ScoreComponentDto;
}

export interface MoveDto {
  furnitureId: string;
  moveType: MoveType;
  fromRoomId: string;
  toRoomId: string;
  fromPose: Pose;
  toPose: Pose;
  locked: boolean;
}

export interface GeometryViolationDto {
  rule_id: string;
  code: string;
  severity: 'hard' | 'quality';
  message: string;
  explanation: string;
  entity_ids: string[];
  room_id: string | null;
  measured: number | null;
  limit: number | null;
  unit: string | null;
}

export interface GeometryReportDto {
  valid: boolean;
  hard_violations: GeometryViolationDto[];
  quality_violations: GeometryViolationDto[];
  rooms: Record<string, Record<string, unknown>>;
  checked_rules: string[];
  config: Record<string, unknown>;
}

export interface AlternativeDto {
  id: string;
  redistributionId: string;
  rank: number;
  score: number;
  scoreBreakdown: ScoreBreakdownDto;
  status: AlternativeStatus;
  moves: MoveDto[];
  validation: GeometryReportDto;
  proposedSnapshot: PlanDocument;
  solverStats: Record<string, unknown>;
  createdAt: string;
}

export interface AlternativeAcceptResponseDto {
  alternativeId: string;
  version: PlanVersionDto;
  created: boolean;
}

export interface ApiIssueDto {
  code: string;
  path: string;
  message: string;
}

export interface ProblemDetailsDto {
  type?: string;
  title?: string;
  status?: number;
  code?: string;
  detail?: string;
  issues?: ApiIssueDto[];
}

export interface DiagnosticDto {
  code: string;
  message: string;
  severity?: string;
  reason?: string;
  suggestion?: string | null;
  furnitureId?: string | null;
  roomId?: string | null;
}
