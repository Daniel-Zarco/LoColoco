import { PlanEditorStore } from './plan-editor.store';
import { makeTestPlan } from './plan.test-fixture';
import type { Furniture } from './plan.models';

function furnitureById(store: PlanEditorStore, id: string): Furniture {
  const furniture = store.furniture().find((item) => item.id === id);
  if (furniture === undefined) {
    throw new Error(`furniture ${id} not found`);
  }
  return furniture;
}

describe('PlanEditorStore', () => {
  let store: PlanEditorStore;

  beforeEach(() => {
    store = new PlanEditorStore();
    store.loadPlan(makeTestPlan());
    store.clearNotice();
  });

  it('loads a detached copy and restores it', () => {
    const original = makeTestPlan();
    store.selectFurniture('f_sofa');
    store.beginDrag('f_sofa');
    store.dragTo(2500, 2200);
    store.endDrag();

    expect(store.hasChanges()).toBe(true);
    expect(store.originalPlan()?.furniture).toEqual(original.furniture);
    expect(furnitureById(store, 'f_sofa').pose.centerMm).toEqual([2500, 2200]);

    store.reset();

    expect(store.hasChanges()).toBe(false);
    expect(store.furniture()).toEqual(original.furniture);
    expect(store.canUndo()).toBe(false);
    expect(store.canRedo()).toBe(false);
  });

  it('selects at most two rooms and reports the third rejection', () => {
    expect(store.selectRoom('room_living')).toBe(true);
    expect(store.selectRoom('room_bed')).toBe(true);
    expect(store.selectRoom('room_bath')).toBe(false);
    expect(store.selectedRoomIds()).toHaveLength(2);
    expect(store.notice()?.kind).toBe('error');
    expect(store.notice()?.message).toContain('dos habitaciones');

    expect(store.selectRoom('room_living')).toBe(true);
    expect(store.selectRoom('room_bath')).toBe(true);
    expect(store.selectedRoomIds()).toEqual(['room_bed', 'room_bath']);
  });

  it('moves furniture with snapping and supports undo/redo', () => {
    store.selectFurniture('f_table');
    expect(store.beginDrag('f_table')).toEqual({ ok: true });
    store.dragTo(2630, 1830);
    store.endDrag();

    expect(furnitureById(store, 'f_table').pose.centerMm).toEqual([2650, 1850]);
    expect(store.canUndo()).toBe(true);
    expect(store.undoLabel()).toBe('Mover mueble');

    store.undo();
    expect(furnitureById(store, 'f_table').pose.centerMm).toEqual([2600, 1800]);
    expect(store.canRedo()).toBe(true);

    store.redo();
    expect(furnitureById(store, 'f_table').pose.centerMm).toEqual([2650, 1850]);
  });

  it('keeps dragged and rotated furniture inside its room', () => {
    store.selectFurniture('f_sofa');
    store.beginDrag('f_sofa');
    store.dragTo(9999, 9999);
    store.endDrag();
    expect(furnitureById(store, 'f_sofa').pose.centerMm).toEqual([3100, 2600]);
    expect(store.selectedFurnitureIssues()).toEqual([]);

    const plan = makeTestPlan();
    const sofa = plan.furniture.find((item) => item.id === 'f_sofa');
    if (sofa === undefined) {
      throw new Error('missing sofa fixture');
    }
    sofa.pose.centerMm = [1200, 450];
    store.loadPlan(plan);
    store.selectFurniture('f_sofa');

    expect(store.rotateSelected().ok).toBe(true);
    expect(furnitureById(store, 'f_sofa').pose.rotationDeg).toBe(90);
    expect(furnitureById(store, 'f_sofa').pose.centerMm).toEqual([1200, 900]);
    expect(store.selectedFurnitureIssues()).toEqual([]);
  });

  it('clamps movement against an L-shaped room instead of its bounding box', () => {
    const plan = makeTestPlan();
    const living = plan.rooms[0];
    if (living === undefined) {
      throw new Error('missing living room fixture');
    }
    living.polygonMm = [
      [0, 0],
      [4000, 0],
      [4000, 1500],
      [1500, 1500],
      [1500, 3000],
      [0, 3000],
    ];
    store.loadPlan(plan);
    store.selectFurniture('f_sofa');
    expect(store.selectedFurnitureIssues()).toEqual([]);

    store.beginDrag('f_sofa');
    store.dragTo(3000, 2200);
    store.endDrag();
    expect(furnitureById(store, 'f_sofa').pose.centerMm).toEqual([1200, 500]);
    expect(store.selectedFurnitureIssues()).toEqual([]);

    store.nudgeSelected(1500, 0);
    expect(furnitureById(store, 'f_sofa').pose.centerMm).toEqual([2700, 500]);
    store.nudgeSelected(0, 1000);
    expect(furnitureById(store, 'f_sofa').pose.centerMm).toEqual([2700, 500]);
    expect(store.selectedFurnitureIssues()).toEqual([]);
  });

  it('detects furniture crossing a concave notch even when its corners are inside', () => {
    const plan = makeTestPlan();
    const living = plan.rooms[0];
    if (living === undefined) {
      throw new Error('missing living room fixture');
    }
    living.polygonMm = [
      [0, 0],
      [3000, 0],
      [3000, 3000],
      [2000, 3000],
      [2000, 1000],
      [1000, 1000],
      [1000, 3000],
      [0, 3000],
    ];
    const table = plan.furniture.find((item) => item.id === 'f_table');
    if (table === undefined) {
      throw new Error('missing table fixture');
    }
    table.pose = {
      centerMm: [1500, 850],
      widthMm: 1200,
      depthMm: 700,
      rotationDeg: 0,
    };
    store.loadPlan(plan);
    store.selectFurniture('f_table');

    expect(store.selectedFurnitureIssues().some((issue) => issue.code === 'OUTSIDE_ROOM')).toBe(
      true,
    );
  });

  it('rotates furniture in 90 degree steps', () => {
    store.selectFurniture('f_table');

    expect(store.rotateSelected().ok).toBe(true);
    expect(furnitureById(store, 'f_table').pose.rotationDeg).toBe(90);
    expect(store.rotateSelected().ok).toBe(true);
    expect(furnitureById(store, 'f_table').pose.rotationDeg).toBe(180);
    expect(store.rotateSelected().ok).toBe(true);
    expect(furnitureById(store, 'f_table').pose.rotationDeg).toBe(270);
    expect(store.rotateSelected().ok).toBe(true);
    expect(furnitureById(store, 'f_table').pose.rotationDeg).toBe(0);
  });

  it('blocks edits while locked and allows unlocking', () => {
    store.selectFurniture('f_bed');

    expect(store.beginDrag('f_bed').ok).toBe(false);
    expect(store.rotateSelected().ok).toBe(false);
    expect(store.updateDimension('widthMm', 1800).ok).toBe(false);
    expect(furnitureById(store, 'f_bed').pose.widthMm).toBe(1600);

    expect(store.toggleLock().ok).toBe(true);
    expect(furnitureById(store, 'f_bed').locked).toBe(false);
    expect(store.rotateSelected().ok).toBe(true);
    expect(furnitureById(store, 'f_bed').pose.rotationDeg).toBe(90);
  });

  it('validates dimensions and ceiling height', () => {
    store.selectFurniture('f_table');

    expect(store.updateDimension('widthMm', 1500).ok).toBe(true);
    expect(furnitureById(store, 'f_table').pose.widthMm).toBe(1500);
    expect(store.updateDimension('widthMm', 50).ok).toBe(false);
    expect(store.notice()?.kind).toBe('error');
    expect(store.updateDimension('heightMm', 3000).ok).toBe(false);
    expect(furnitureById(store, 'f_table').heightMm).toBe(450);
    expect(store.updateDimension('heightMm', 2400).ok).toBe(true);
    expect(furnitureById(store, 'f_table').heightMm).toBe(2400);
  });

  it('nudges by grid or by exact increments when snapping is disabled', () => {
    store.selectFurniture('f_table');

    expect(store.nudgeSelected(30, 0).ok).toBe(true);
    expect(furnitureById(store, 'f_table').pose.centerMm).toEqual([2650, 1800]);

    store.toggleLayer('snap');
    expect(store.nudgeSelected(30, 0).ok).toBe(true);
    expect(furnitureById(store, 'f_table').pose.centerMm).toEqual([2680, 1800]);
  });

  it('reports overlap warnings while editing inside the room', () => {
    store.selectFurniture('f_table');
    store.beginDrag('f_table');
    store.dragTo(1200, 500);
    store.endDrag();

    expect(store.selectedFurnitureIssues().some((issue) => issue.code === 'OVERLAP')).toBe(true);
  });

  it('keeps reporting outside-room warnings for persisted invalid data', () => {
    const plan = makeTestPlan();
    const sofa = plan.furniture.find((item) => item.id === 'f_sofa');
    if (sofa === undefined) {
      throw new Error('missing sofa fixture');
    }
    sofa.pose.centerMm = [5000, 1000];
    store.loadPlan(plan);
    store.selectFurniture('f_sofa');

    expect(store.selectedFurnitureIssues().some((issue) => issue.code === 'OUTSIDE_ROOM')).toBe(
      true,
    );
  });

  it('clamps drags to the plan envelope and ignores no-op drags', () => {
    store.selectFurniture('f_sofa');
    store.beginDrag('f_sofa');
    store.dragTo(-9999, -9999);
    store.endDrag();

    expect(furnitureById(store, 'f_sofa').pose.centerMm).toEqual([900, 400]);
    expect(store.canUndo()).toBe(true);

    store.undo();
    expect(store.canUndo()).toBe(false);

    store.selectFurniture('f_table');
    store.beginDrag('f_table');
    store.dragTo(2600, 1800);
    store.endDrag();
    expect(store.canUndo()).toBe(false);
  });

  it('supports backwards rotation and undo of lock changes', () => {
    store.selectFurniture('f_table');
    expect(store.rotateSelected(-1).ok).toBe(true);
    expect(furnitureById(store, 'f_table').pose.rotationDeg).toBe(270);
    store.undo();
    expect(furnitureById(store, 'f_table').pose.rotationDeg).toBe(0);

    store.selectFurniture('f_bed');
    expect(store.toggleLock().ok).toBe(true);
    expect(furnitureById(store, 'f_bed').locked).toBe(false);
    store.undo();
    expect(furnitureById(store, 'f_bed').locked).toBe(true);
  });

  it('rejects non numeric, negative and oversized dimensions', () => {
    store.selectFurniture('f_table');

    expect(store.updateDimension('widthMm', Number.NaN).ok).toBe(false);
    expect(store.updateDimension('widthMm', -10).ok).toBe(false);
    expect(store.updateDimension('widthMm', 10_001).ok).toBe(false);
    expect(store.updateDimension('heightMm', 0).ok).toBe(false);
    expect(furnitureById(store, 'f_table').pose.widthMm).toBe(1000);
  });

  it('blocks nudging while locked', () => {
    store.selectFurniture('f_bed');
    expect(store.nudgeSelected(50, 0).ok).toBe(false);
    expect(furnitureById(store, 'f_bed').pose.centerMm).toEqual([5600, 1000]);
  });

  it('clears history and selection when resetting', () => {
    store.selectFurniture('f_sofa');
    store.toggleLock();
    store.selectRoom('room_living');

    store.reset();

    expect(store.selectedFurnitureId()).toBeNull();
    expect(store.selectedRoomIds()).toEqual([]);
    expect(store.canUndo()).toBe(false);
    expect(store.hasChanges()).toBe(false);
  });

  it('blocks mutations and undo in read-only versions', () => {
    store.setReadOnly(true);
    store.selectFurniture('f_sofa');

    expect(store.beginDrag('f_sofa').ok).toBe(false);
    expect(store.rotateSelected().ok).toBe(false);
    expect(store.toggleLock().ok).toBe(false);
    expect(store.nudgeSelected(50, 0).ok).toBe(false);

    store.undo();
    expect(store.notice()?.kind).toBe('warning');
    expect(store.notice()?.message).toContain('solo lectura');
  });

  it('adopts a server version without keeping local undo history', () => {
    store.selectFurniture('f_sofa');
    store.rotateSelected();
    const saved = makeTestPlan();
    saved.furniture = saved.furniture.map((item) =>
      item.id === 'f_sofa' ? { ...item, pose: { ...item.pose, rotationDeg: 180 } } : item,
    );

    store.acceptServerPlan(saved, 'Versión guardada');

    expect(store.hasChanges()).toBe(false);
    expect(store.canUndo()).toBe(false);
    expect(store.readOnly()).toBe(false);
    expect(furnitureById(store, 'f_sofa').pose.rotationDeg).toBe(180);
    expect(store.notice()?.message).toContain('guardada');
  });

  it('toggles editor layers', () => {
    expect(store.layers().grid).toBe(true);
    store.toggleLayer('grid');
    expect(store.layers().grid).toBe(false);
    store.toggleLayer('snap');
    expect(store.layers().snap).toBe(false);
  });
});
