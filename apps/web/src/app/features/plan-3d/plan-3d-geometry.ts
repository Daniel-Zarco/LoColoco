import { clamp, wallFrame } from '../plan-editor/plan-geometry';
import type { OpeningKind, Wall } from '../plan-editor/plan.models';

export const MM_TO_METERS = 0.001;

export interface WorldPoint3 {
  x: number;
  y: number;
  z: number;
}

export interface WallBoxDescriptor {
  center: [number, number, number];
  size: [number, number, number];
  rotationY: number;
  role: 'wall' | 'sill' | 'header';
}

export interface OpeningMarkerDescriptor {
  id: string;
  wallId: string;
  kind: OpeningKind;
  center: [number, number, number];
  widthM: number;
  heightM: number;
  bottomM: number;
  rotationY: number;
  startMm: number;
  endMm: number;
}

export interface Wall3dDescriptor {
  boxes: WallBoxDescriptor[];
  openings: OpeningMarkerDescriptor[];
}

export function planToWorld(xMm: number, yMm: number, elevationMm = 0): WorldPoint3 {
  return {
    x: xMm * MM_TO_METERS,
    y: elevationMm * MM_TO_METERS,
    z: yMm * MM_TO_METERS,
  };
}

export function rotationYFromPlanDegrees(rotationDeg: number): number {
  return -(rotationDeg * Math.PI) / 180;
}

export function wallRotationY(wall: Wall): number {
  const frame = wallFrame(wall);
  return -Math.atan2(frame.unitY, frame.unitX);
}

export function buildWall3d(wall: Wall, includeOpenings = true): Wall3dDescriptor {
  const frame = wallFrame(wall);
  const boxes: WallBoxDescriptor[] = [];
  const openings: OpeningMarkerDescriptor[] = [];
  const wallHeight = Math.max(0, wall.heightMm);
  const rotationY = wallRotationY(wall);
  const addBox = (
    startMm: number,
    endMm: number,
    bottomMm: number,
    topMm: number,
    role: WallBoxDescriptor['role'],
  ): void => {
    const lengthMm = endMm - startMm;
    const heightMm = topMm - bottomMm;
    if (lengthMm <= 0 || heightMm <= 0) {
      return;
    }
    const centerDistanceMm = (startMm + endMm) / 2;
    const centerMm = {
      x: frame.x + frame.unitX * centerDistanceMm,
      y: frame.y + frame.unitY * centerDistanceMm,
    };
    const center = planToWorld(centerMm.x, centerMm.y, (bottomMm + topMm) / 2);
    boxes.push({
      center: [center.x, center.y, center.z],
      size: [lengthMm * MM_TO_METERS, heightMm * MM_TO_METERS, wall.thicknessMm * MM_TO_METERS],
      rotationY,
      role,
    });
  };
  const sortedOpenings = includeOpenings
    ? [...wall.openings].sort((first, second) => first.offsetMm - second.offsetMm)
    : [];
  let cursorMm = 0;
  for (const opening of sortedOpenings) {
    const startMm = clamp(opening.offsetMm, 0, frame.lengthMm);
    const endMm = clamp(opening.offsetMm + opening.widthMm, 0, frame.lengthMm);
    if (endMm <= startMm) {
      continue;
    }
    addBox(cursorMm, startMm, 0, wallHeight, 'wall');
    const bottomMm = opening.kind === 'window' ? Math.max(0, opening.sillMm ?? 0) : 0;
    const topMm = Math.min(wallHeight, bottomMm + opening.heightMm);
    if (bottomMm > 0) {
      addBox(startMm, endMm, 0, bottomMm, 'sill');
    }
    if (topMm < wallHeight) {
      addBox(startMm, endMm, topMm, wallHeight, 'header');
    }
    if (topMm > bottomMm) {
      const centerDistanceMm = (startMm + endMm) / 2;
      const centerMm = {
        x: frame.x + frame.unitX * centerDistanceMm,
        y: frame.y + frame.unitY * centerDistanceMm,
      };
      const center = planToWorld(centerMm.x, centerMm.y, (bottomMm + topMm) / 2);
      openings.push({
        id: opening.id,
        wallId: wall.id,
        kind: opening.kind,
        center: [center.x, center.y, center.z],
        widthM: (endMm - startMm) * MM_TO_METERS,
        heightM: (topMm - bottomMm) * MM_TO_METERS,
        bottomM: bottomMm * MM_TO_METERS,
        rotationY,
        startMm,
        endMm,
      });
    }
    cursorMm = Math.max(cursorMm, endMm);
  }
  addBox(cursorMm, frame.lengthMm, 0, wallHeight, 'wall');
  return { boxes, openings };
}
