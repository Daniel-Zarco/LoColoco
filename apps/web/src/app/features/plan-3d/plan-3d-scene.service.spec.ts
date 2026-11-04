import * as THREE from 'three';

import { makeTestPlan } from '../plan-editor/plan.test-fixture';
import { Plan3dSceneService } from './plan-3d-scene.service';

describe('Plan3dSceneService', () => {
  const service = new Plan3dSceneService();

  it('builds floors, walls, openings and furniture from the canonical plan', () => {
    const build = service.build(makeTestPlan());

    expect(build.stats.rooms).toBe(3);
    expect(build.stats.walls).toBe(4);
    expect(build.stats.wallBoxes).toBeGreaterThan(0);
    expect(build.stats.openings).toBe(4);
    expect(build.stats.furniture).toBe(4);
    expect(build.stats.materials).toBeGreaterThan(0);
    expect(build.stats.geometries).toBeGreaterThan(0);
    expect(build.stats.textures).toBeGreaterThan(0);
    expect(build.bounds.isEmpty()).toBe(false);
    expect(build.wallGroups).toHaveLength(4);

    const floors = build.root.getObjectByName('floors');
    const furniture = build.root.getObjectByName('furniture');
    expect(floors?.children).toHaveLength(3);
    expect(furniture?.children).toHaveLength(4);

    service.dispose(build.root);
  });

  it('places recognizable furniture in meters within the canonical footprint', () => {
    const build = service.build(makeTestPlan());
    const sofa = build.root.getObjectByName('furniture:f_sofa') as THREE.Group;
    const bounds = new THREE.Box3().setFromObject(sofa);
    const size = bounds.getSize(new THREE.Vector3());

    expect(sofa.position.x).toBeCloseTo(1.2);
    expect(sofa.position.z).toBeCloseTo(0.5);
    expect(sofa.position.y).toBeCloseTo(0);
    expect(sofa.rotation.y).toBeCloseTo(0);
    expect(size.x).toBeLessThanOrEqual(1.801);
    expect(size.y).toBeLessThanOrEqual(0.851);
    expect(size.z).toBeLessThanOrEqual(0.801);
    expect(size.x).toBeGreaterThan(1.6);
    expect(size.z).toBeGreaterThan(0.6);
    service.dispose(build.root);
  });

  it('keeps the locked footprint identifiable and dimensionally exact', () => {
    const build = service.build(makeTestPlan());
    const bed = build.root.getObjectByName('furniture:f_bed') as THREE.Group;
    const bounds = new THREE.Box3().setFromObject(bed);
    const size = bounds.getSize(new THREE.Vector3());

    expect(bed.getObjectByName('locked-outline')).toBeTruthy();
    expect(size.x).toBeCloseTo(1.6);
    expect(size.y).toBeCloseTo(0.6);
    expect(size.z).toBeCloseTo(2);
    service.dispose(build.root);
  });

  it('builds door leaves and window glass from canonical openings', () => {
    const build = service.build(makeTestPlan());
    expect(build.root.getObjectByName('door-leaf:door_living')).toBeTruthy();
    expect(build.root.getObjectByName('window-glass:window_living')).toBeTruthy();
    expect(build.root.getObjectByName('window-sill:window_living')).toBeTruthy();
    expect(build.root.getObjectByName('opening:door_living')).toBeTruthy();
    service.dispose(build.root);
  });

  it('keeps room floors on their canonical polygons', () => {
    const build = service.build(makeTestPlan());
    const floor = build.root.getObjectByName('floor:room_living') as THREE.Mesh;
    const bounds = new THREE.Box3().setFromObject(floor);

    expect(bounds.min.x).toBeCloseTo(0);
    expect(bounds.max.x).toBeCloseTo(4);
    expect(bounds.min.z).toBeCloseTo(0);
    expect(bounds.max.z).toBeCloseTo(3);
    expect(bounds.min.y).toBeCloseTo(0);
    expect(bounds.max.y).toBeCloseTo(0);
    service.dispose(build.root);
  });

  it('applies the clockwise canonical rotation to furniture volumes', () => {
    const plan = makeTestPlan();
    const bed = plan.furniture.find((item) => item.id === 'f_bed');
    if (bed === undefined) {
      throw new Error('missing bed fixture');
    }
    bed.pose.rotationDeg = 90;
    const build = service.build(plan);
    const mesh = build.root.getObjectByName('furniture:f_bed') as THREE.Group;

    expect(mesh.rotation.y).toBeCloseTo(-Math.PI / 2);
    service.dispose(build.root);
  });
});
