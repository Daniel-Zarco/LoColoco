import { computed, Injectable, signal } from '@angular/core';

import {
  clamp,
  furnitureInsideRoom,
  furnitureOverlap,
  MAX_FURNITURE_MM,
  MIN_FURNITURE_MM,
  planBounds,
  roomBounds,
  rotatedSize,
  sameFurnitureState,
  snapValue,
} from './plan-geometry';
import type {
  Bounds,
  EditResult,
  EditorDimensionField,
  EditorNotice,
  Furniture,
  LayerState,
  PlanDocument,
  Room,
  RotationDeg,
  ValidationIssue,
} from './plan.models';

interface HistoryEntry {
  label: string;
  furniture: Furniture[];
}

const MAX_HISTORY = 80;
const ROTATIONS: RotationDeg[] = [0, 90, 180, 270];
const DEFAULT_LAYERS: LayerState = {
  walls: true,
  openings: true,
  furniture: true,
  grid: true,
  snap: true,
};

function clone<T>(value: T): T {
  return structuredClone(value);
}

@Injectable({ providedIn: 'root' })
export class PlanEditorStore {
  private readonly _originalPlan = signal<PlanDocument | null>(null);
  private readonly _furniture = signal<Furniture[]>([]);
  private readonly _selectedFurnitureId = signal<string | null>(null);
  private readonly _selectedRoomIds = signal<string[]>([]);
  private readonly _undoStack = signal<HistoryEntry[]>([]);
  private readonly _redoStack = signal<HistoryEntry[]>([]);
  private readonly _notice = signal<EditorNotice | null>(null);
  private readonly _layers = signal<LayerState>({ ...DEFAULT_LAYERS });
  private readonly _documentEpoch = signal(0);
  private readonly _panMode = signal(false);
  private readonly _readOnly = signal(false);
  private dragBaseline: Furniture[] | null = null;
  private dragFurnitureId: string | null = null;

  readonly originalPlan = this._originalPlan.asReadonly();
  readonly furniture = this._furniture.asReadonly();
  readonly selectedFurnitureId = this._selectedFurnitureId.asReadonly();
  readonly selectedRoomIds = this._selectedRoomIds.asReadonly();
  readonly notice = this._notice.asReadonly();
  readonly layers = this._layers.asReadonly();
  readonly documentEpoch = this._documentEpoch.asReadonly();
  readonly panMode = this._panMode.asReadonly();
  readonly readOnly = this._readOnly.asReadonly();

  readonly plan = computed<PlanDocument | null>(() => {
    const original = this._originalPlan();
    if (original === null) {
      return null;
    }
    return { ...original, furniture: this._furniture() };
  });

  readonly rooms = computed<Room[]>(() => this.plan()?.rooms ?? []);
  readonly bounds = computed<Bounds | null>(() => {
    const plan = this.plan();
    return plan === null ? null : planBounds(plan);
  });
  readonly selectedFurniture = computed<Furniture | null>(() => {
    const id = this._selectedFurnitureId();
    return id === null ? null : (this._furniture().find((item) => item.id === id) ?? null);
  });
  readonly selectedRoomIdsSet = computed(() => new Set(this._selectedRoomIds()));
  readonly selectedRooms = computed<Room[]>(() => {
    const selected = this.selectedRoomIdsSet();
    return this.rooms().filter((room) => selected.has(room.id));
  });
  readonly canUndo = computed(() => this._undoStack().length > 0);
  readonly canRedo = computed(() => this._redoStack().length > 0);
  readonly undoLabel = computed(() => this._undoStack().at(-1)?.label ?? 'Deshacer');
  readonly redoLabel = computed(() => this._redoStack().at(-1)?.label ?? 'Rehacer');
  readonly hasChanges = computed(() => {
    const original = this._originalPlan();
    return original !== null && !sameFurnitureState(original.furniture, this._furniture());
  });
  readonly selectedRoomLabel = computed(() => {
    const count = this._selectedRoomIds().length;
    return `${count} de 2 habitaciones`;
  });

  readonly selectedFurnitureIssues = computed<ValidationIssue[]>(() => {
    const furniture = this.selectedFurniture();
    if (furniture === null) {
      return [];
    }
    const issues: ValidationIssue[] = [];
    const room = this.rooms().find((item) => item.id === furniture.roomId);
    if (room === undefined) {
      issues.push({
        code: 'ROOM_MISSING',
        severity: 'error',
        message: 'El mueble no pertenece a una habitación del plano.',
      });
      return issues;
    }
    if (!furnitureInsideRoom(furniture, room)) {
      issues.push({
        code: 'OUTSIDE_ROOM',
        severity: 'warning',
        message: `El mueble sobresale de ${room.name}.`,
      });
    }
    if (furniture.heightMm > room.ceilingHeightMm) {
      issues.push({
        code: 'ABOVE_CEILING',
        severity: 'error',
        message: `La altura supera el techo de ${room.ceilingHeightMm} mm.`,
      });
    }
    for (const other of this._furniture()) {
      if (other.id === furniture.id || other.roomId !== furniture.roomId) {
        continue;
      }
      if (furnitureOverlap(furniture, other) > 1) {
        issues.push({
          code: 'OVERLAP',
          severity: 'warning',
          message: `Solapa con ${other.label}.`,
        });
      }
    }
    return issues;
  });

  loadPlan(plan: PlanDocument, options: { readOnly?: boolean; notice?: string } = {}): void {
    this._originalPlan.set(clone(plan));
    this._furniture.set(clone(plan.furniture));
    this._selectedFurnitureId.set(null);
    this._selectedRoomIds.set([]);
    this._undoStack.set([]);
    this._redoStack.set([]);
    this._layers.set({ ...DEFAULT_LAYERS });
    this._panMode.set(false);
    this._readOnly.set(options.readOnly ?? false);
    this.cancelDrag();
    this._notice.set({
      kind: options.readOnly ? 'info' : 'success',
      message:
        options.notice ??
        `${plan.rooms.length} habitaciones y ${plan.furniture.length} muebles cargados.`,
    });
    this._documentEpoch.update((epoch) => epoch + 1);
  }

  acceptServerPlan(plan: PlanDocument, notice: string): void {
    const selectedFurnitureId = this._selectedFurnitureId();
    const selectedRoomIds = this._selectedRoomIds();
    this._originalPlan.set(clone(plan));
    this._furniture.set(clone(plan.furniture));
    this._selectedFurnitureId.set(
      selectedFurnitureId !== null && plan.furniture.some((item) => item.id === selectedFurnitureId)
        ? selectedFurnitureId
        : null,
    );
    this._selectedRoomIds.set(
      selectedRoomIds.filter((roomId) => plan.rooms.some((room) => room.id === roomId)),
    );
    this._undoStack.set([]);
    this._redoStack.set([]);
    this._readOnly.set(false);
    this._notice.set({ kind: 'success', message: notice });
  }

  setReadOnly(readOnly: boolean): void {
    if (readOnly) {
      this.cancelDrag();
    }
    this._readOnly.set(readOnly);
  }

  selectFurniture(furnitureId: string | null): void {
    if (furnitureId !== null && !this._furniture().some((item) => item.id === furnitureId)) {
      this.setNotice('error', 'El mueble seleccionado no existe.');
      return;
    }
    this._selectedFurnitureId.set(furnitureId);
  }

  selectRoom(roomId: string): boolean {
    if (!this.rooms().some((room) => room.id === roomId)) {
      this.setNotice('error', 'La habitación seleccionada no existe.');
      return false;
    }
    const selected = this._selectedRoomIds();
    if (selected.includes(roomId)) {
      this._selectedRoomIds.set(selected.filter((id) => id !== roomId));
      return true;
    }
    if (selected.length >= 2) {
      this.setNotice('error', 'Solo puedes seleccionar dos habitaciones para una redistribución.');
      return false;
    }
    this._selectedRoomIds.set([...selected, roomId]);
    return true;
  }

  clearRoomSelection(): void {
    this._selectedRoomIds.set([]);
  }

  beginDrag(furnitureId: string): EditResult {
    if (this._readOnly()) {
      return this.failEdit('La versión seleccionada es de solo lectura.');
    }
    const furniture = this._furniture().find((item) => item.id === furnitureId);
    if (furniture === undefined) {
      return { ok: false, message: 'El mueble no existe.' };
    }
    this._selectedFurnitureId.set(furnitureId);
    if (furniture.locked) {
      this.setNotice('warning', `${furniture.label} está bloqueado. Desbloquéalo para moverlo.`);
      return { ok: false, message: 'Mueble bloqueado.' };
    }
    this.dragBaseline = clone(this._furniture());
    this.dragFurnitureId = furnitureId;
    return { ok: true };
  }

  dragTo(centerX: number, centerY: number): void {
    if (this._readOnly()) {
      return;
    }
    const furnitureId = this.dragFurnitureId;
    if (furnitureId === null || this.dragBaseline === null) {
      return;
    }
    this._furniture.update((items) =>
      items.map((item) => {
        if (item.id !== furnitureId || item.locked) {
          return item;
        }
        const center = this.clampCenter(item, [centerX, centerY]);
        return { ...item, pose: { ...item.pose, centerMm: center } };
      }),
    );
  }

  endDrag(): void {
    if (this.dragBaseline === null) {
      return;
    }
    if (!sameFurnitureState(this.dragBaseline, this._furniture())) {
      this.pushUndo('Mover mueble', this.dragBaseline);
      const furniture = this.selectedFurniture();
      if (furniture !== null) {
        const firstIssue = this.selectedFurnitureIssues()[0];
        if (firstIssue !== undefined) {
          this.setNotice('warning', firstIssue.message);
        }
      }
    }
    this.dragBaseline = null;
    this.dragFurnitureId = null;
  }

  cancelDrag(): void {
    if (this.dragBaseline !== null) {
      this._furniture.set(clone(this.dragBaseline));
    }
    this.dragBaseline = null;
    this.dragFurnitureId = null;
  }

  nudgeSelected(deltaX: number, deltaY: number): EditResult {
    if (this._readOnly()) {
      return this.failEdit('La versión seleccionada es de solo lectura.');
    }
    const furniture = this.selectedFurniture();
    if (furniture === null) {
      return { ok: false, message: 'Selecciona un mueble.' };
    }
    if (furniture.locked) {
      return { ok: false, message: 'El mueble está bloqueado.' };
    }
    const center = this.clampCenter(furniture, [
      furniture.pose.centerMm[0] + deltaX,
      furniture.pose.centerMm[1] + deltaY,
    ]);
    return this.commitFurniture(
      { ...furniture, pose: { ...furniture.pose, centerMm: center } },
      'Mover mueble',
    );
  }

  rotateSelected(direction: 1 | -1 = 1): EditResult {
    if (this._readOnly()) {
      return this.failEdit('La versión seleccionada es de solo lectura.');
    }
    const furniture = this.selectedFurniture();
    if (furniture === null) {
      return { ok: false, message: 'Selecciona un mueble.' };
    }
    if (furniture.locked) {
      this.setNotice('warning', 'Desbloquea el mueble para rotarlo.');
      return { ok: false, message: 'El mueble está bloqueado.' };
    }
    const index = ROTATIONS.indexOf(furniture.pose.rotationDeg);
    const nextIndex = (index + direction + ROTATIONS.length) % ROTATIONS.length;
    const rotation = ROTATIONS[nextIndex] ?? 0;
    const rotated = { ...furniture, pose: { ...furniture.pose, rotationDeg: rotation } };
    const center = this.clampCenter(rotated, rotated.pose.centerMm);
    return this.commitFurniture(
      { ...rotated, pose: { ...rotated.pose, centerMm: center } },
      'Rotar mueble',
    );
  }

  toggleLock(): EditResult {
    if (this._readOnly()) {
      return this.failEdit('La versión seleccionada es de solo lectura.');
    }
    const furniture = this.selectedFurniture();
    if (furniture === null) {
      return { ok: false, message: 'Selecciona un mueble.' };
    }
    const nextLocked = !furniture.locked;
    const result = this.commitFurniture(
      { ...furniture, locked: nextLocked },
      nextLocked ? 'Bloquear mueble' : 'Desbloquear mueble',
    );
    if (result.ok) {
      this.setNotice(
        'info',
        nextLocked
          ? `${furniture.label} bloqueado: no se moverá en la generación.`
          : `${furniture.label} desbloqueado.`,
      );
    }
    return result;
  }

  updateDimension(field: EditorDimensionField, rawValue: number): EditResult {
    if (this._readOnly()) {
      return this.failEdit('La versión seleccionada es de solo lectura.');
    }
    const furniture = this.selectedFurniture();
    if (furniture === null) {
      return { ok: false, message: 'Selecciona un mueble.' };
    }
    if (furniture.locked) {
      this.setNotice('warning', 'Desbloquea el mueble para editar sus medidas.');
      return { ok: false, message: 'El mueble está bloqueado.' };
    }
    if (!Number.isFinite(rawValue)) {
      return this.failEdit('Introduce un número válido.');
    }
    const value = Math.round(rawValue);
    if (value < MIN_FURNITURE_MM || value > MAX_FURNITURE_MM) {
      return this.failEdit(
        `La medida debe estar entre ${MIN_FURNITURE_MM} y ${MAX_FURNITURE_MM} mm.`,
      );
    }
    const room = this.rooms().find((item) => item.id === furniture.roomId);
    if (field === 'heightMm' && room !== undefined && value > room.ceilingHeightMm) {
      return this.failEdit(`La altura no puede superar ${room.ceilingHeightMm} mm.`);
    }
    if (field === 'heightMm') {
      return this.commitFurniture({ ...furniture, heightMm: value }, 'Cambiar altura');
    }
    const pose = { ...furniture.pose, [field]: value };
    return this.commitFurniture({ ...furniture, pose }, 'Cambiar medidas');
  }

  undo(): void {
    if (this._readOnly()) {
      this.setNotice('warning', 'La versión seleccionada es de solo lectura.');
      return;
    }
    const stack = this._undoStack();
    const entry = stack.at(-1);
    if (entry === undefined) {
      return;
    }
    this._redoStack.update((items) => [
      ...items,
      { label: entry.label, furniture: clone(this._furniture()) },
    ]);
    this._undoStack.set(stack.slice(0, -1));
    this._furniture.set(clone(entry.furniture));
    this.ensureSelectionExists();
    this.setNotice('info', `Deshecho: ${entry.label}.`);
  }

  redo(): void {
    if (this._readOnly()) {
      this.setNotice('warning', 'La versión seleccionada es de solo lectura.');
      return;
    }
    const stack = this._redoStack();
    const entry = stack.at(-1);
    if (entry === undefined) {
      return;
    }
    this._undoStack.update((items) => [
      ...items,
      { label: entry.label, furniture: clone(this._furniture()) },
    ]);
    this._redoStack.set(stack.slice(0, -1));
    this._furniture.set(clone(entry.furniture));
    this.ensureSelectionExists();
    this.setNotice('info', `Rehecho: ${entry.label}.`);
  }

  reset(): void {
    if (this._readOnly()) {
      this.setNotice('warning', 'La versión seleccionada es de solo lectura.');
      return;
    }
    const original = this._originalPlan();
    if (original === null) {
      return;
    }
    this._furniture.set(clone(original.furniture));
    this._selectedFurnitureId.set(null);
    this._selectedRoomIds.set([]);
    this._undoStack.set([]);
    this._redoStack.set([]);
    this.cancelDrag();
    this.setNotice('success', 'Se restauró el plano original.');
  }

  togglePanMode(): void {
    this._panMode.update((active) => !active);
  }

  toggleLayer(layer: keyof LayerState): void {
    this._layers.update((state) => ({ ...state, [layer]: !state[layer] }));
  }

  setNotice(kind: EditorNotice['kind'], message: string): void {
    this._notice.set({ kind, message });
  }

  clearNotice(): void {
    this._notice.set(null);
  }

  isRoomSelected(roomId: string): boolean {
    return this.selectedRoomIdsSet().has(roomId);
  }

  private commitFurniture(next: Furniture, label: string): EditResult {
    if (this._readOnly()) {
      return this.failEdit('La versión seleccionada es de solo lectura.');
    }
    const current = this.selectedFurniture();
    if (current === null) {
      return { ok: false, message: 'Selecciona un mueble.' };
    }
    if (JSON.stringify(current) === JSON.stringify(next)) {
      return { ok: true };
    }
    this.pushUndo(label, this._furniture());
    this._furniture.update((items) => items.map((item) => (item.id === next.id ? next : item)));
    this._redoStack.set([]);
    return { ok: true };
  }

  private pushUndo(label: string, furniture: Furniture[]): void {
    const entry: HistoryEntry = { label, furniture: clone(furniture) };
    this._undoStack.update((items) => [...items.slice(-(MAX_HISTORY - 1)), entry]);
    this._redoStack.set([]);
  }

  private failEdit(message: string): EditResult {
    this.setNotice('error', message);
    return { ok: false, message };
  }

  private clampCenter(
    furniture: Furniture,
    [centerX, centerY]: [number, number],
  ): [number, number] {
    const room = this.rooms().find((item) => item.id === furniture.roomId);
    const bounds = room === undefined ? this.bounds() : roomBounds(room);
    if (bounds === null) {
      return [Math.round(centerX), Math.round(centerY)];
    }
    const [width, depth] = rotatedSize(
      furniture.pose.widthMm,
      furniture.pose.depthMm,
      furniture.pose.rotationDeg,
    );
    const halfWidth = width / 2;
    const halfDepth = depth / 2;
    const snappedStep = this._layers().snap ? 50 : 1;
    const minX = Math.min(bounds.minX + halfWidth, bounds.maxX - halfWidth);
    const maxX = Math.max(bounds.minX + halfWidth, bounds.maxX - halfWidth);
    const minY = Math.min(bounds.minY + halfDepth, bounds.maxY - halfDepth);
    const maxY = Math.max(bounds.minY + halfDepth, bounds.maxY - halfDepth);
    const center: [number, number] = [
      snapValue(clamp(centerX, minX, maxX), snappedStep),
      snapValue(clamp(centerY, minY, maxY), snappedStep),
    ];
    if (
      room !== undefined &&
      !furnitureInsideRoom({ ...furniture, pose: { ...furniture.pose, centerMm: center } }, room)
    ) {
      return furniture.pose.centerMm;
    }
    return center;
  }

  private ensureSelectionExists(): void {
    const id = this._selectedFurnitureId();
    if (id !== null && !this._furniture().some((item) => item.id === id)) {
      this._selectedFurnitureId.set(null);
    }
  }
}
