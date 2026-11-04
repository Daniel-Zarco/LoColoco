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
  return JSON.stringify({
    rooms: plan.rooms,
    walls: plan.walls,
    furniture: plan.furniture.map((item) => ({
      id: item.id,
      catalogId: item.catalogId,
      roomId: item.roomId,
      widthMm: item.pose.widthMm,
      depthMm: item.pose.depthMm,
      heightMm: item.heightMm,
    })),
  });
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
