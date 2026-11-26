import type { Wall } from '../plan-editor/plan.models';
import {
  buildWall3d,
  planToWorld,
  rotationYFromPlanDegrees,
  wallRotationY,
} from './plan-3d-geometry';

function wall(overrides: Partial<Wall> = {}): Wall {
  return {
    id: 'wall_test',
    startMm: [0, 0],
    endMm: [4000, 0],
    thicknessMm: 100,
    heightMm: 2600,
    loadBearing: false,
    openings: [],
    ...overrides,
  };
}

describe('plan-3d geometry', () => {
  it('maps plan millimeters to meter world coordinates without changing orientation', () => {
    expect(planToWorld(1000, 2000, 500)).toEqual({ x: 1, y: 0.5, z: 2 });
    expect(rotationYFromPlanDegrees(90)).toBeCloseTo(-Math.PI / 2);
    expect(rotationYFromPlanDegrees(270)).toBeCloseTo((-3 * Math.PI) / 2);
  });

  it('rotates walls from the canonical clockwise plan system to Three.js Y rotation', () => {
    expect(wallRotationY(wall())).toBeCloseTo(0);
    expect(wallRotationY(wall({ startMm: [0, 0], endMm: [0, 2000] }))).toBeCloseTo(-Math.PI / 2);
    expect(wallRotationY(wall({ startMm: [0, 0], endMm: [-2000, 0] }))).toBeCloseTo(-Math.PI);
  });

  it('cuts a door opening into side segments and a header', () => {
    const descriptor = buildWall3d(
      wall({
        openings: [
          {
            id: 'door',
            kind: 'door',
            offsetMm: 1500,
            widthMm: 800,
            heightMm: 2100,
          },
        ],
      }),
    );

    expect(descriptor.boxes).toHaveLength(3);
    expect(descriptor.boxes.map((box) => box.role)).toEqual(['wall', 'header', 'wall']);
    expect(descriptor.openings).toHaveLength(1);
    expect(descriptor.openings[0]?.bottomM).toBe(0);
    expect(descriptor.openings[0]?.heightM).toBe(2.1);
    expect(descriptor.openings[0]?.widthM).toBe(0.8);
    expect(descriptor.openings[0]?.center[0]).toBeCloseTo(1.9);
    expect(descriptor.openings[0]?.center[2]).toBeCloseTo(0);
  });

  it('keeps walls solid when the openings layer is hidden', () => {
    const descriptor = buildWall3d(
      wall({
        openings: [
          {
            id: 'door',
            kind: 'door',
            offsetMm: 1500,
            widthMm: 800,
            heightMm: 2100,
          },
        ],
      }),
      false,
    );

    expect(descriptor.boxes).toHaveLength(1);
    expect(descriptor.boxes[0]?.size).toEqual([4, 2.6, 0.1]);
    expect(descriptor.openings).toHaveLength(0);
  });

  it('keeps a window sill and adds the lintel above it', () => {
    const descriptor = buildWall3d(
      wall({
        openings: [
          {
            id: 'window',
            kind: 'window',
            offsetMm: 1000,
            widthMm: 1200,
            heightMm: 1200,
            sillMm: 900,
          },
        ],
      }),
    );

    expect(descriptor.boxes).toHaveLength(4);
    expect(descriptor.boxes.map((box) => box.role)).toEqual(['wall', 'sill', 'header', 'wall']);
    expect(descriptor.openings[0]?.bottomM).toBe(0.9);
    expect(descriptor.openings[0]?.heightM).toBe(1.2);
    expect(descriptor.openings[0]?.center[1]).toBeCloseTo(1.5);
  });

  it('does not invent a sill when the canonical window omits sillMm', () => {
    const descriptor = buildWall3d(
      wall({
        openings: [
          {
            id: 'window-without-sill',
            kind: 'window',
            offsetMm: 1000,
            widthMm: 1200,
            heightMm: 1200,
          },
        ],
      }),
    );

    expect(descriptor.boxes.map((box) => box.role)).toEqual(['wall', 'header', 'wall']);
    expect(descriptor.openings[0]?.bottomM).toBe(0);
  });

  it('keeps wall thickness and height in world meters', () => {
    const descriptor = buildWall3d(wall());
    expect(descriptor.boxes).toHaveLength(1);
    expect(descriptor.boxes[0]?.size).toEqual([4, 2.6, 0.1]);
    expect(descriptor.boxes[0]?.center).toEqual([2, 1.3, 0]);
  });
});
