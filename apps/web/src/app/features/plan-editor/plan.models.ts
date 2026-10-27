export type RotationDeg = 0 | 90 | 180 | 270;

export type RoomType =
  | 'living_room'
  | 'bedroom'
  | 'kitchen'
  | 'bathroom'
  | 'office'
  | 'dining'
  | 'hallway'
  | 'storage'
  | 'other';

export type OpeningKind = 'door' | 'window' | 'passage';

export interface PointMm {
  0: number;
  1: number;
}

export interface CoordinateSystem {
  origin: 'top-left';
  xAxis: 'right';
  yAxis: 'down';
  rotation: 'clockwise';
}

export interface Room {
  id: string;
  name: string;
  type: RoomType;
  polygonMm: number[][];
  ceilingHeightMm: number;
}

export interface DoorSwing {
  hinge: 'start' | 'end';
  side: 'interior' | 'exterior';
  angleDeg: number;
}

export interface Opening {
  id: string;
  kind: OpeningKind;
  offsetMm: number;
  widthMm: number;
  heightMm: number;
  sillMm?: number | null;
  roomId?: string | null;
  swing?: DoorSwing | null;
}

export interface Wall {
  id: string;
  startMm: [number, number];
  endMm: [number, number];
  thicknessMm: number;
  heightMm: number;
  loadBearing: boolean;
  openings: Opening[];
}

export interface Clearance {
  front?: number;
  back?: number;
  left?: number;
  right?: number;
}

export interface Pose {
  centerMm: [number, number];
  widthMm: number;
  depthMm: number;
  rotationDeg: RotationDeg;
}

export interface Furniture {
  id: string;
  catalogId: string;
  roomId: string;
  label: string;
  pose: Pose;
  heightMm: number;
  locked: boolean;
  clearanceMm?: Clearance;
  groupKey?: string | null;
  tags?: string[];
}

export interface PlanMetadata {
  source?: string | null;
  notes?: string | null;
  createdAt?: string | null;
}

export interface PlanDocument {
  schemaVersion: '0.1.0';
  catalogVersion: string;
  units: 'mm';
  coordinateSystem: CoordinateSystem;
  id: string;
  name: string;
  rooms: Room[];
  walls: Wall[];
  furniture: Furniture[];
  metadata?: PlanMetadata | null;
}

export type EditorDimensionField = 'widthMm' | 'depthMm' | 'heightMm';

export type NoticeKind = 'info' | 'success' | 'warning' | 'error';

export interface EditorNotice {
  kind: NoticeKind;
  message: string;
}

export interface ValidationIssue {
  code: string;
  severity: 'warning' | 'error';
  message: string;
}

export interface Bounds {
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
  width: number;
  height: number;
}

export interface EditResult {
  ok: boolean;
  message?: string;
}

export interface LayerState {
  walls: boolean;
  openings: boolean;
  furniture: boolean;
  grid: boolean;
  snap: boolean;
}
