import * as THREE from 'three';

import type { Furniture, RotationDeg } from '../plan-editor/plan.models';
import { GeometryCache, createFurnitureMaterials } from './plan-3d-assets';
import { buildFurnitureModel } from './plan-3d-furniture';

const MODELS: Array<{
  catalogId: string;
  widthMm: number;
  depthMm: number;
  heightMm: number;
  rotationDeg?: RotationDeg;
}> = [
  { catalogId: 'sofa_3p', widthMm: 2200, depthMm: 900, heightMm: 850 },
  { catalogId: 'armchair', widthMm: 850, depthMm: 850, heightMm: 900 },
  { catalogId: 'coffee_table', widthMm: 1100, depthMm: 600, heightMm: 450 },
  { catalogId: 'dining_table', widthMm: 1600, depthMm: 900, heightMm: 750 },
  { catalogId: 'fridge', widthMm: 700, depthMm: 700, heightMm: 1850 },
  { catalogId: 'stove', widthMm: 600, depthMm: 600, heightMm: 900 },
  { catalogId: 'counter_120', widthMm: 1200, depthMm: 600, heightMm: 900 },
  { catalogId: 'kitchen_sink', widthMm: 800, depthMm: 600, heightMm: 900 },
  { catalogId: 'dishwasher', widthMm: 600, depthMm: 600, heightMm: 850 },
  { catalogId: 'bed_160', widthMm: 1600, depthMm: 2000, heightMm: 600 },
  { catalogId: 'nightstand_45', widthMm: 450, depthMm: 400, heightMm: 550 },
  { catalogId: 'wardrobe_1p', widthMm: 1000, depthMm: 600, heightMm: 2200, rotationDeg: 90 },
  { catalogId: 'dresser_120', widthMm: 1200, depthMm: 500, heightMm: 800 },
  { catalogId: 'bed_135', widthMm: 1350, depthMm: 1900, heightMm: 600 },
  { catalogId: 'bed_90', widthMm: 900, depthMm: 1900, heightMm: 500 },
  { catalogId: 'desk_120', widthMm: 1200, depthMm: 600, heightMm: 750, rotationDeg: 90 },
  { catalogId: 'chair', widthMm: 450, depthMm: 450, heightMm: 900 },
  { catalogId: 'toilet', widthMm: 400, depthMm: 650, heightMm: 800 },
  { catalogId: 'bathroom_sink', widthMm: 600, depthMm: 450, heightMm: 850 },
  { catalogId: 'shower', widthMm: 900, depthMm: 900, heightMm: 2000 },
  { catalogId: 'unknown_piece', widthMm: 500, depthMm: 500, heightMm: 500 },
];

describe('plan-3d procedural furniture', () => {
  const materials = createFurnitureMaterials();
  const cache = new GeometryCache();

  for (const model of MODELS) {
    it(`builds ${model.catalogId} within its canonical footprint`, () => {
      const item = furniture(model);
      const result = buildFurnitureModel(item, materials, cache);
      const bounds = new THREE.Box3().setFromObject(result);
      const size = bounds.getSize(new THREE.Vector3());

      expect(result.children.length).toBeGreaterThan(0);
      expect(size.x).toBeLessThanOrEqual(model.widthMm / 1000 + 0.001);
      expect(size.y).toBeLessThanOrEqual(model.heightMm / 1000 + 0.001);
      expect(size.z).toBeLessThanOrEqual(model.depthMm / 1000 + 0.001);
      expect(bounds.min.y).toBeGreaterThanOrEqual(-0.001);
      expect(result.userData['footprintM']).toEqual([
        model.widthMm / 1000,
        model.heightMm / 1000,
        model.depthMm / 1000,
      ]);
    });
  }

  it('adds an amber outline to locked furniture without changing its volume', () => {
    const item = furniture({ ...MODELS[9]!, catalogId: 'bed_160' });
    item.locked = true;
    const result = buildFurnitureModel(item, materials, cache);
    const outline = result.getObjectByName('locked-outline');
    const selection = result.getObjectByName('selected-outline');
    const bounds = new THREE.Box3().setFromObject(result);
    const size = bounds.getSize(new THREE.Vector3());

    expect(outline).toBeTruthy();
    expect((outline as THREE.LineSegments).visible).toBe(true);
    expect(selection).toBeTruthy();
    expect((selection as THREE.LineSegments).visible).toBe(false);
    expect(size.x).toBeCloseTo(1.6);
    expect(size.y).toBeCloseTo(0.6);
    expect(size.z).toBeCloseTo(2);
  });
});

function furniture(model: (typeof MODELS)[number]): Furniture {
  return {
    id: `f_${model.catalogId}`,
    catalogId: model.catalogId,
    roomId: 'room_living',
    label: model.catalogId,
    pose: {
      centerMm: [2000, 2000],
      widthMm: model.widthMm,
      depthMm: model.depthMm,
      rotationDeg: model.rotationDeg ?? 0,
    },
    heightMm: model.heightMm,
    locked: false,
  };
}
