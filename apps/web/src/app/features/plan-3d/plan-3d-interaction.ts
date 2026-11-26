import type { Object3D } from 'three';

import type { PlanDocument } from '../plan-editor/plan.models';

export interface GroundPoint {
  x: number;
  z: number;
}

export interface PlanPointMm {
  x: number;
  y: number;
}

export function structuralSignature(plan: PlanDocument): string {
  const rooms = [...plan.rooms]
    .sort((first, second) => compareIds(first.id, second.id))
    .map((room) => ({
      id: room.id,
      type: room.type,
      polygonMm: room.polygonMm,
      ceilingHeightMm: room.ceilingHeightMm,
    }));
  const walls = [...plan.walls]
    .sort((first, second) => compareIds(first.id, second.id))
    .map((wall) => ({
      id: wall.id,
      startMm: wall.startMm,
      endMm: wall.endMm,
      thicknessMm: wall.thicknessMm,
      heightMm: wall.heightMm,
      loadBearing: wall.loadBearing,
      openings: [...wall.openings]
        .sort((first, second) => compareIds(first.id, second.id))
        .map((opening) => ({
          id: opening.id,
          kind: opening.kind,
          offsetMm: opening.offsetMm,
          widthMm: opening.widthMm,
          heightMm: opening.heightMm,
          sillMm: opening.sillMm ?? null,
          roomId: opening.roomId ?? null,
          swing:
            opening.swing === null || opening.swing === undefined
              ? null
              : {
                  hinge: opening.swing.hinge,
                  side: opening.swing.side,
                  angleDeg: opening.swing.angleDeg,
                },
        })),
    }));
  const furniture = [...plan.furniture]
    .sort((first, second) => compareIds(first.id, second.id))
    .map((item) => ({
      id: item.id,
      catalogId: item.catalogId,
      widthMm: item.pose.widthMm,
      depthMm: item.pose.depthMm,
      heightMm: item.heightMm,
    }));

  return JSON.stringify({ rooms, walls, furniture });
}

function compareIds(first: string, second: string): number {
  return first < second ? -1 : first > second ? 1 : 0;
}

export function worldToPlanMm(point: GroundPoint): PlanPointMm {
  return { x: point.x * 1000, y: point.z * 1000 };
}

export function dragCenterMm(
  ground: GroundPoint,
  offsetXMm: number,
  offsetYMm: number,
): [number, number] {
  return [ground.x * 1000 + offsetXMm, ground.z * 1000 + offsetYMm];
}

export function pointerMoved(
  startX: number,
  startY: number,
  currentX: number,
  currentY: number,
  threshold = 4,
): boolean {
  return Math.hypot(currentX - startX, currentY - startY) >= threshold;
}

export function furnitureIdFromObject(object: Object3D, root: Object3D): string | null {
  let current: Object3D | null = object;
  while (current !== null) {
    const id = current.userData['furnitureId'];
    if (typeof id === 'string') {
      return id;
    }
    if (current === root) {
      break;
    }
    current = current.parent;
  }
  return null;
}
