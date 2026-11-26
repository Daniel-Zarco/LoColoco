import * as THREE from 'three';

import { makeTestPlan } from '../plan-editor/plan.test-fixture';
import {
  dragCenterMm,
  furnitureIdFromObject,
  pointerMoved,
  structuralSignature,
  worldToPlanMm,
} from './plan-3d-interaction';

describe('plan-3d interaction helpers', () => {
  it('converts world meters to canonical plan millimeters', () => {
    expect(worldToPlanMm({ x: 1.25, z: 2.75 })).toEqual({ x: 1250, y: 2750 });
  });

  it('preserves the grab offset when dragging on the ground plane', () => {
    expect(dragCenterMm({ x: 2.1, z: 1.4 }, 120, -80)).toEqual([2220, 1320]);
  });

  it('uses a movement threshold to distinguish click from drag', () => {
    expect(pointerMoved(10, 10, 12, 12)).toBe(false);
    expect(pointerMoved(10, 10, 14, 10)).toBe(true);
    expect(pointerMoved(10, 10, 30, 10, 20)).toBe(true);
  });

  it('keeps scene structure stable for pose and lock-only changes', () => {
    const plan = makeTestPlan();
    const signature = structuralSignature(plan);
    const changed = structuredClone(plan);
    changed.furniture[0]!.pose.centerMm = [3500, 2200];
    changed.furniture[0]!.pose.rotationDeg = 90;
    changed.furniture[0]!.locked = true;
    changed.furniture[0]!.roomId = 'room_bed';
    changed.walls[0]!.openings[0]!.sillMm = null;
    changed.furniture.reverse();

    expect(structuralSignature(changed)).toBe(signature);
  });

  it('detects footprint, room geometry and wall changes as structural changes', () => {
    const plan = makeTestPlan();
    const signature = structuralSignature(plan);
    const resized = structuredClone(plan);
    resized.furniture[0]!.pose.widthMm += 100;
    expect(structuralSignature(resized)).not.toBe(signature);

    const movedRoom = structuredClone(plan);
    movedRoom.rooms[0]!.polygonMm[0] = [100, 100];
    expect(structuralSignature(movedRoom)).not.toBe(signature);

    const changedWall = structuredClone(plan);
    changedWall.walls[0]!.heightMm += 100;
    expect(structuralSignature(changedWall)).not.toBe(signature);
  });

  it('resolves nested submesh hits to their canonical furniture id', () => {
    const root = new THREE.Group();
    const furniture = new THREE.Group();
    furniture.userData['furnitureId'] = 'f_sofa';
    const nested = new THREE.Group();
    const mesh = new THREE.Mesh();
    nested.add(mesh);
    furniture.add(nested);
    root.add(furniture);

    expect(furnitureIdFromObject(mesh, root)).toBe('f_sofa');
    expect(furnitureIdFromObject(new THREE.Mesh(), root)).toBeNull();
  });
});
