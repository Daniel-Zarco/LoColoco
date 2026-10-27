import type {
  Bounds,
  Furniture,
  Opening,
  PlanDocument,
  Room,
  RotationDeg,
  Wall,
} from './plan.models';

export const ROOM_TOLERANCE_MM = 10;
export const MIN_FURNITURE_MM = 100;
export const MAX_FURNITURE_MM = 10_000;
export const MIN_ZOOM = 0.45;
export const MAX_ZOOM = 5;

export function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

export function snapValue(value: number, step: number): number {
  if (step <= 1) {
    return Math.round(value);
  }
  return Math.round(value / step) * step;
}

export function roomBounds(room: Room): Bounds {
  const xs = room.polygonMm.map((point) => point[0] ?? 0);
  const ys = room.polygonMm.map((point) => point[1] ?? 0);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  return {
    minX,
    minY,
    maxX,
    maxY,
    width: maxX - minX,
    height: maxY - minY,
  };
}

export function rotatedSize(
  widthMm: number,
  depthMm: number,
  rotationDeg: RotationDeg,
): [number, number] {
  return rotationDeg === 90 || rotationDeg === 270 ? [depthMm, widthMm] : [widthMm, depthMm];
}

export function furnitureBounds(furniture: Furniture): Bounds {
  const [width, depth] = rotatedSize(
    furniture.pose.widthMm,
    furniture.pose.depthMm,
    furniture.pose.rotationDeg,
  );
  const [centerX, centerY] = furniture.pose.centerMm;
  const halfWidth = width / 2;
  const halfDepth = depth / 2;
  return {
    minX: centerX - halfWidth,
    maxX: centerX + halfWidth,
    minY: centerY - halfDepth,
    maxY: centerY + halfDepth,
    width,
    height: depth,
  };
}

export function planBounds(plan: PlanDocument): Bounds {
  const points: Array<[number, number]> = [];
  for (const room of plan.rooms) {
    for (const point of room.polygonMm) {
      points.push([point[0] ?? 0, point[1] ?? 0]);
    }
  }
  for (const wall of plan.walls) {
    points.push(wall.startMm, wall.endMm);
  }
  for (const furniture of plan.furniture) {
    const bounds = furnitureBounds(furniture);
    points.push([bounds.minX, bounds.minY], [bounds.maxX, bounds.maxY]);
  }
  if (points.length === 0) {
    return {
      minX: 0,
      minY: 0,
      maxX: 10_000,
      maxY: 10_000,
      width: 10_000,
      height: 10_000,
    };
  }
  const xs = points.map((point) => point[0]);
  const ys = points.map((point) => point[1]);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  return {
    minX,
    minY,
    maxX,
    maxY,
    width: maxX - minX,
    height: maxY - minY,
  };
}

export function furnitureInsideRoom(furniture: Furniture, room: Room): boolean {
  const bounds = furnitureBounds(furniture);
  const roomBox = roomBounds(room);
  return (
    bounds.minX >= roomBox.minX - ROOM_TOLERANCE_MM &&
    bounds.minY >= roomBox.minY - ROOM_TOLERANCE_MM &&
    bounds.maxX <= roomBox.maxX + ROOM_TOLERANCE_MM &&
    bounds.maxY <= roomBox.maxY + ROOM_TOLERANCE_MM
  );
}

export function furnitureOverlap(first: Furniture, second: Furniture): number {
  const a = furnitureBounds(first);
  const b = furnitureBounds(second);
  const width = Math.max(0, Math.min(a.maxX, b.maxX) - Math.max(a.minX, b.minX));
  const height = Math.max(0, Math.min(a.maxY, b.maxY) - Math.max(a.minY, b.minY));
  return width * height;
}

export function wallFrame(wall: Wall): {
  x: number;
  y: number;
  angleDeg: number;
  lengthMm: number;
  unitX: number;
  unitY: number;
} {
  const [x, y] = wall.startMm;
  const dx = wall.endMm[0] - x;
  const dy = wall.endMm[1] - y;
  const lengthMm = Math.hypot(dx, dy);
  return {
    x,
    y,
    angleDeg: (Math.atan2(dy, dx) * 180) / Math.PI,
    lengthMm,
    unitX: lengthMm === 0 ? 1 : dx / lengthMm,
    unitY: lengthMm === 0 ? 0 : dy / lengthMm,
  };
}

export function openingCenter(
  wall: Wall,
  opening: Opening,
): { x: number; y: number; angleDeg: number } {
  const frame = wallFrame(wall);
  const distance = opening.offsetMm + opening.widthMm / 2;
  return {
    x: frame.x + frame.unitX * distance,
    y: frame.y + frame.unitY * distance,
    angleDeg: frame.angleDeg,
  };
}

export function doorSwingPath(wall: Wall, opening: Opening): string {
  const frame = wallFrame(wall);
  const hingeAtStart = opening.swing?.hinge !== 'end';
  const hingeDistance = hingeAtStart ? opening.offsetMm : opening.offsetMm + opening.widthMm;
  const hingeX = frame.x + frame.unitX * hingeDistance;
  const hingeY = frame.y + frame.unitY * hingeDistance;
  const direction = hingeAtStart ? 1 : -1;
  const radius = opening.widthMm;
  const endX = hingeX + frame.unitY * radius * direction;
  const endY = hingeY - frame.unitX * radius * direction;
  return `M ${hingeX} ${hingeY} L ${endX} ${endY}`;
}

export function formatMm(value: number): string {
  return `${Math.round(value).toLocaleString('es-ES')} mm`;
}

export function formatMeters(value: number): string {
  return `${(value / 1000).toLocaleString('es-ES', {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  })} m`;
}

export function sameFurnitureState(
  first: readonly Furniture[],
  second: readonly Furniture[],
): boolean {
  return JSON.stringify(first) === JSON.stringify(second);
}
