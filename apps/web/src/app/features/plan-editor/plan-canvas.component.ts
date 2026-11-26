import {
  afterNextRender,
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  effect,
  inject,
  input,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import type { ElementRef } from '@angular/core';

import {
  clamp,
  formatMeters,
  formatMm,
  furnitureBounds,
  MAX_ZOOM,
  MIN_ZOOM,
  openingCenter,
  roomBounds,
  wallFrame,
} from './plan-geometry';
import type { Bounds, Furniture, Opening, Room, RotationDeg, Wall } from './plan.models';
import { PlanEditorStore } from './plan-editor.store';
import { OptimizationStore } from '../plan-workspace/optimization.store';

interface ViewBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

interface RoomView {
  room: Room;
  points: string;
  labelX: number;
  labelY: number;
  areaM2: string;
  selected: boolean;
}

interface LabelRect {
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
}

interface WallView {
  wall: Wall;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

interface OpeningLeaf {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

interface OpeningView {
  opening: Opening;
  wall: Wall;
  x: number;
  y: number;
  angleDeg: number;
  thicknessMm: number;
  leaf: OpeningLeaf | null;
}

interface FurnitureView {
  furniture: Furniture;
  x: number;
  y: number;
  width: number;
  depth: number;
  rotation: RotationDeg;
  category: string;
  selected: boolean;
  warning: boolean;
  showLabel: boolean;
}

interface PanState {
  pointerId: number;
  startX: number;
  startY: number;
  panX: number;
  panY: number;
  moved: boolean;
}

interface DragState {
  pointerId: number;
  offsetX: number;
  offsetY: number;
  startX: number;
  startY: number;
  moved: boolean;
}

interface PinchState {
  startDistance: number;
  startZoom: number;
}

@Component({
  selector: 'app-plan-canvas',
  templateUrl: './plan-canvas.component.html',
  styleUrl: './plan-canvas.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PlanCanvasComponent {
  protected readonly store = inject(PlanEditorStore);
  protected readonly optimization = inject(OptimizationStore);
  readonly safeTop = input(64);
  readonly safeBottom = input(0);
  private readonly svgRef = viewChild.required<ElementRef<SVGSVGElement>>('canvas');
  private readonly canvasShellRef = viewChild.required<ElementRef<HTMLElement>>('canvasShell');
  private readonly toolbarRef = viewChild.required<ElementRef<HTMLElement>>('canvasToolbar');
  private readonly destroyRef = inject(DestroyRef);
  private readonly canvasSize = signal({ width: 0, height: 0 });
  private readonly toolbarReserve = signal(88);
  private readonly activePointers = new Map<number, { x: number; y: number }>();
  private panState: PanState | null = null;
  private dragState: DragState | null = null;
  private pinchState: PinchState | null = null;
  private suppressClick = false;

  readonly zoom = signal(1);
  readonly pan = signal({ x: 0, y: 0 });
  readonly zoomPercent = computed(() => `${Math.round(this.zoom() * 100)} %`);

  constructor() {
    effect(() => {
      this.store.documentEpoch();
      untracked(() => this.resetViewportState());
    });

    afterNextRender(() => {
      const shell = this.canvasShellRef().nativeElement;
      const toolbar = this.toolbarRef().nativeElement;
      const measure = (): void => this.measureCanvas(shell, toolbar);
      measure();
      if (typeof ResizeObserver === 'undefined') {
        return;
      }
      const observer = new ResizeObserver(measure);
      observer.observe(shell);
      observer.observe(toolbar);
      this.destroyRef.onDestroy(() => observer.disconnect());
    });
  }

  private resetViewportState(): void {
    this.zoom.set(1);
    this.pan.set({ x: 0, y: 0 });
    this.activePointers.clear();
    this.panState = null;
    this.dragState = null;
    this.pinchState = null;
    this.suppressClick = false;
  }

  protected readonly baseView = computed<ViewBox>(() => {
    const bounds = this.store.bounds();
    if (bounds === null) {
      return { x: 0, y: 0, width: 1000, height: 1000 };
    }
    const size = this.canvasSize();
    if (size.width <= 0 || size.height <= 0) {
      return fallbackView(bounds);
    }
    return fittedView(
      bounds,
      size,
      this.safeTop(),
      Math.max(this.toolbarReserve(), this.safeBottom()),
    );
  });

  protected readonly viewBoxValues = computed<ViewBox>(() => {
    const base = this.baseView();
    const zoom = this.zoom();
    const pan = this.pan();
    const width = base.width / zoom;
    const height = base.height / zoom;
    return {
      x: base.x + base.width / 2 + pan.x - width / 2,
      y: base.y + base.height / 2 + pan.y - height / 2,
      width,
      height,
    };
  });

  protected readonly viewBox = computed(() => {
    const box = this.viewBoxValues();
    return `${box.x} ${box.y} ${box.width} ${box.height}`;
  });

  protected readonly roomViews = computed<RoomView[]>(() => {
    const plan = this.store.plan();
    if (plan === null) {
      return [];
    }
    return plan.rooms.map((room) => {
      const bounds = roomBounds(room);
      const areaM2 = ((bounds.width * bounds.height) / 1_000_000).toLocaleString('es-ES', {
        maximumFractionDigits: 1,
        minimumFractionDigits: 1,
      });
      const label = placeRoomLabel(room, bounds, areaM2, plan.furniture, plan.walls);
      return {
        room,
        points: room.polygonMm.map((point) => `${point[0]},${point[1]}`).join(' '),
        labelX: label.x,
        labelY: label.y,
        areaM2,
        selected: this.store.isRoomSelected(room.id),
      };
    });
  });

  protected readonly wallViews = computed<WallView[]>(() => {
    const plan = this.store.plan();
    if (plan === null) {
      return [];
    }
    return plan.walls.map((wall) => ({
      wall,
      x1: wall.startMm[0],
      y1: wall.startMm[1],
      x2: wall.endMm[0],
      y2: wall.endMm[1],
    }));
  });

  protected readonly openingViews = computed<OpeningView[]>(() => {
    const plan = this.store.plan();
    if (plan === null) {
      return [];
    }
    return plan.walls.flatMap((wall) =>
      wall.openings.map((opening) => {
        const center = openingCenter(wall, opening);
        return {
          opening,
          wall,
          x: center.x,
          y: center.y,
          angleDeg: center.angleDeg,
          thicknessMm: wall.thicknessMm,
          leaf: openingLeaf(wall, opening, plan.rooms),
        };
      }),
    );
  });

  protected readonly furnitureViews = computed<FurnitureView[]>(() => {
    const selected = this.store.selectedFurnitureId();
    const selectedWarning = this.store.selectedFurnitureIssues().length > 0;
    return this.store.furniture().map((furniture) => ({
      furniture,
      x: furniture.pose.centerMm[0],
      y: furniture.pose.centerMm[1],
      width: furniture.pose.widthMm,
      depth: furniture.pose.depthMm,
      rotation: furniture.pose.rotationDeg,
      category: this.categoryFor(furniture.catalogId),
      selected: selected === furniture.id,
      warning: selected === furniture.id && selectedWarning,
      showLabel: furniture.pose.widthMm >= 650 && furniture.pose.depthMm >= 300,
    }));
  });

  protected readonly planSizeLabel = computed(() => {
    const bounds = this.store.bounds();
    return bounds === null
      ? 'Sin plano'
      : `${formatMeters(bounds.width)} × ${formatMeters(bounds.height)}`;
  });

  protected readonly roomCount = computed(() => this.store.selectedRoomIds().length);

  protected rotateSelected(): void {
    this.store.rotateSelected();
  }

  protected toggleSelectedLock(): void {
    this.store.toggleLock();
  }

  zoomIn(): void {
    this.zoom.set(clamp(this.zoom() * 1.2, MIN_ZOOM, MAX_ZOOM));
  }

  zoomOut(): void {
    this.zoom.set(clamp(this.zoom() / 1.2, MIN_ZOOM, MAX_ZOOM));
  }

  fit(): void {
    this.zoom.set(1);
    this.pan.set({ x: 0, y: 0 });
  }

  protected onWheel(event: WheelEvent): void {
    event.preventDefault();
    const factor = event.deltaY < 0 ? 1.12 : 1 / 1.12;
    this.zoomAtPoint(factor, event.clientX, event.clientY);
  }

  protected onPointerDown(event: PointerEvent): void {
    if (event.pointerType === 'touch') {
      this.activePointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      if (this.activePointers.size === 2) {
        this.startPinch();
        this.capturePointer(event.pointerId);
        event.preventDefault();
        return;
      }
    }
    const isPanGesture =
      this.store.panMode() || event.button === 1 || event.pointerType === 'touch';
    if (!isPanGesture || event.button === 2) {
      return;
    }
    this.panState = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      panX: this.pan().x,
      panY: this.pan().y,
      moved: false,
    };
    this.capturePointer(event.pointerId);
    event.preventDefault();
  }

  protected onPointerMove(event: PointerEvent): void {
    if (event.pointerType === 'touch') {
      this.activePointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      if (this.pinchState !== null && this.activePointers.size >= 2) {
        this.updatePinch();
        event.preventDefault();
        return;
      }
    }
    if (this.panState !== null && this.panState.pointerId === event.pointerId) {
      const deltaX = event.clientX - this.panState.startX;
      const deltaY = event.clientY - this.panState.startY;
      if (Math.abs(deltaX) + Math.abs(deltaY) > 3) {
        this.panState.moved = true;
        this.suppressClick = true;
      }
      const box = this.viewBoxValues();
      const rect = this.svgRect();
      const scaleX = box.width / Math.max(1, rect.width);
      const scaleY = box.height / Math.max(1, rect.height);
      this.pan.set({
        x: this.panState.panX - deltaX * scaleX,
        y: this.panState.panY - deltaY * scaleY,
      });
      event.preventDefault();
      return;
    }
    if (this.dragState !== null && this.dragState.pointerId === event.pointerId) {
      const point = this.planPoint(event.clientX, event.clientY);
      const deltaX = event.clientX - this.dragState.startX;
      const deltaY = event.clientY - this.dragState.startY;
      if (Math.abs(deltaX) + Math.abs(deltaY) > 3) {
        this.dragState.moved = true;
      }
      this.store.dragTo(point.x + this.dragState.offsetX, point.y + this.dragState.offsetY);
      event.preventDefault();
    }
  }

  protected onPointerUp(event: PointerEvent): void {
    this.releasePointer(event.pointerId);
    if (event.pointerType === 'touch') {
      this.activePointers.delete(event.pointerId);
      if (this.activePointers.size < 2) {
        this.pinchState = null;
      }
    }
    if (this.dragState !== null && this.dragState.pointerId === event.pointerId) {
      this.store.endDrag();
      if (this.dragState.moved) {
        this.suppressClick = true;
      }
      this.dragState = null;
    }
    if (this.panState !== null && this.panState.pointerId === event.pointerId) {
      if (this.panState.moved) {
        this.suppressClick = true;
      }
      this.panState = null;
    }
    if (event.pointerType === 'touch') {
      event.preventDefault();
    }
    this.releaseSuppressedClick();
  }

  protected onPointerCancel(event: PointerEvent): void {
    this.activePointers.delete(event.pointerId);
    this.pinchState = null;
    if (this.dragState?.pointerId === event.pointerId) {
      this.store.cancelDrag();
      this.dragState = null;
    }
    if (this.panState?.pointerId === event.pointerId) {
      this.panState = null;
    }
    this.suppressClick = false;
    this.releasePointer(event.pointerId);
  }

  protected onFurniturePointerDown(event: PointerEvent, furniture: Furniture): void {
    if (this.store.panMode() || event.button !== 0) {
      return;
    }
    event.stopPropagation();
    event.preventDefault();
    this.store.selectFurniture(furniture.id);
    const result = this.store.beginDrag(furniture.id);
    if (!result.ok) {
      return;
    }
    const point = this.planPoint(event.clientX, event.clientY);
    this.dragState = {
      pointerId: event.pointerId,
      offsetX: furniture.pose.centerMm[0] - point.x,
      offsetY: furniture.pose.centerMm[1] - point.y,
      startX: event.clientX,
      startY: event.clientY,
      moved: false,
    };
    this.capturePointer(event.pointerId);
  }

  protected onFurnitureClick(event: MouseEvent, furniture: Furniture): void {
    event.stopPropagation();
    if (!this.store.panMode() && !this.suppressClick) {
      this.store.selectFurniture(furniture.id);
    }
  }

  protected onRoomClick(event: MouseEvent, room: Room): void {
    event.stopPropagation();
    if (this.store.panMode() || this.suppressClick) {
      return;
    }
    this.store.selectRoom(room.id);
  }

  protected onCanvasClick(event: MouseEvent): void {
    if (this.store.panMode() || this.suppressClick) {
      return;
    }
    const target = event.target as Element | null;
    if (
      target?.tagName.toLowerCase() === 'svg' ||
      target?.classList.contains('canvas-background')
    ) {
      this.store.selectFurniture(null);
    }
  }

  protected onRoomKeydown(event: KeyboardEvent, room: Room): void {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      this.store.selectRoom(room.id);
    }
  }

  protected onFurnitureKeydown(event: KeyboardEvent, furniture: Furniture): void {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      this.store.selectFurniture(furniture.id);
    }
  }

  protected counterRotation(view: FurnitureView): number {
    return -view.rotation;
  }

  protected insetDimension(value: number, inset: number): number {
    return Math.max(0, value - inset * 2);
  }

  protected furnitureAria(view: FurnitureView): string {
    return [
      view.furniture.label,
      `${formatMm(view.furniture.pose.widthMm)} por ${formatMm(view.furniture.pose.depthMm)}`,
      `rotación ${view.furniture.pose.rotationDeg} grados`,
      view.furniture.locked ? 'bloqueado' : 'editable',
    ].join(', ');
  }

  protected categoryFor(catalogId: string): string {
    const code = catalogId.toLowerCase();
    if (code.includes('bed') || code.includes('nightstand')) {
      return 'bed';
    }
    if (code.includes('sofa') || code.includes('armchair') || code.includes('chair')) {
      return 'seating';
    }
    if (code.includes('table') || code.includes('desk')) {
      return 'table';
    }
    if (code.includes('wardrobe') || code.includes('dresser') || code.includes('shelf')) {
      return 'storage';
    }
    if (code.includes('toilet') || code.includes('bath') || code.includes('shower')) {
      return 'bath';
    }
    if (
      code.includes('fridge') ||
      code.includes('stove') ||
      code.includes('sink') ||
      code.includes('counter') ||
      code.includes('dishwasher') ||
      code.includes('washing')
    ) {
      return 'appliance';
    }
    return 'other';
  }

  protected roomClass(type: string): string {
    return `room-${type}`;
  }

  protected openingClass(opening: Opening): string {
    const kind =
      opening.kind === 'door' && (opening.swing === undefined || opening.swing === null)
        ? 'passage'
        : opening.kind;
    return `opening-${kind}`;
  }

  private startPinch(): void {
    const points = [...this.activePointers.values()].slice(0, 2);
    if (points.length < 2) {
      return;
    }
    this.pinchState = {
      startDistance: Math.hypot(points[0]!.x - points[1]!.x, points[0]!.y - points[1]!.y),
      startZoom: this.zoom(),
    };
    this.panState = null;
    this.suppressClick = true;
  }

  private updatePinch(): void {
    if (this.pinchState === null) {
      return;
    }
    const points = [...this.activePointers.values()].slice(0, 2);
    if (points.length < 2) {
      return;
    }
    const distance = Math.hypot(points[0]!.x - points[1]!.x, points[0]!.y - points[1]!.y);
    if (this.pinchState.startDistance <= 0) {
      return;
    }
    this.zoom.set(
      clamp(
        this.pinchState.startZoom * (distance / this.pinchState.startDistance),
        MIN_ZOOM,
        MAX_ZOOM,
      ),
    );
  }

  private zoomAtPoint(factor: number, clientX: number, clientY: number): void {
    const before = this.viewBoxValues();
    const rect = this.svgRect();
    const fractionX = (clientX - rect.left) / Math.max(1, rect.width);
    const fractionY = (clientY - rect.top) / Math.max(1, rect.height);
    const pointX = before.x + fractionX * before.width;
    const pointY = before.y + fractionY * before.height;
    const nextZoom = clamp(this.zoom() * factor, MIN_ZOOM, MAX_ZOOM);
    const base = this.baseView();
    const width = base.width / nextZoom;
    const height = base.height / nextZoom;
    const centerX = pointX - (fractionX - 0.5) * width;
    const centerY = pointY - (fractionY - 0.5) * height;
    const baseCenterX = base.x + base.width / 2;
    const baseCenterY = base.y + base.height / 2;
    this.zoom.set(nextZoom);
    this.pan.set({ x: centerX - baseCenterX, y: centerY - baseCenterY });
  }

  private planPoint(clientX: number, clientY: number): { x: number; y: number } {
    const rect = this.svgRect();
    const box = this.viewBoxValues();
    return {
      x: box.x + ((clientX - rect.left) / Math.max(1, rect.width)) * box.width,
      y: box.y + ((clientY - rect.top) / Math.max(1, rect.height)) * box.height,
    };
  }

  private svgRect(): DOMRect {
    return this.svgRef().nativeElement.getBoundingClientRect();
  }

  private measureCanvas(shell: HTMLElement, toolbar: HTMLElement): void {
    const shellRect = shell.getBoundingClientRect();
    const toolbarRect = toolbar.getBoundingClientRect();
    this.canvasSize.set({ width: shellRect.width, height: shellRect.height });
    if (shellRect.height > 0 && toolbarRect.height > 0) {
      this.toolbarReserve.set(Math.max(64, Math.round(shellRect.bottom - toolbarRect.top + 18)));
    }
  }

  private capturePointer(pointerId: number): void {
    const svg = this.svgRef().nativeElement as SVGSVGElement & {
      setPointerCapture?: (id: number) => void;
    };
    svg.setPointerCapture?.(pointerId);
  }

  private releasePointer(pointerId: number): void {
    const svg = this.svgRef().nativeElement as SVGSVGElement & {
      releasePointerCapture?: (id: number) => void;
      hasPointerCapture?: (id: number) => boolean;
    };
    if (svg.hasPointerCapture?.(pointerId) === true) {
      svg.releasePointerCapture?.(pointerId);
    }
  }

  private releaseSuppressedClick(): void {
    setTimeout(() => {
      this.suppressClick = false;
    }, 0);
  }
}

function fallbackView(bounds: Bounds): ViewBox {
  const padding = Math.max(550, Math.max(bounds.width, bounds.height) * 0.04);
  return {
    x: bounds.minX - padding,
    y: bounds.minY - padding,
    width: bounds.width + padding * 2,
    height: bounds.height + padding * 2,
  };
}

function fittedView(
  bounds: Bounds,
  size: { width: number; height: number },
  safeTopPx: number,
  safeBottomPx: number,
): ViewBox {
  const top = clamp(safeTopPx, 16, Math.max(16, size.height * 0.34));
  const bottom = clamp(safeBottomPx, 56, Math.max(56, size.height * 0.38));
  const horizontalInset = size.width <= 700 ? 20 : 34;
  const availableWidth = Math.max(1, size.width - horizontalInset * 2);
  const availableHeight = Math.max(1, size.height - top - bottom);
  const padding = Math.max(300, Math.max(bounds.width, bounds.height) * 0.04);
  const contentWidth = bounds.width + padding * 2;
  const contentHeight = bounds.height + padding * 2;
  const scale = Math.min(availableWidth / contentWidth, availableHeight / contentHeight);
  const width = size.width / scale;
  const height = size.height / scale;
  const centerX = bounds.minX + bounds.width / 2;
  const centerY = bounds.minY + bounds.height / 2;
  const safeCenterX = horizontalInset + availableWidth / 2;
  const safeCenterY = top + availableHeight / 2;
  return {
    x: centerX - (safeCenterX / size.width) * width,
    y: centerY - (safeCenterY / size.height) * height,
    width,
    height,
  };
}

function placeRoomLabel(
  room: Room,
  bounds: Bounds,
  areaM2: string,
  furniture: readonly Furniture[],
  walls: readonly Wall[],
): { x: number; y: number } {
  const labelWidth = Math.max(room.name.length * 128, areaM2.length * 84) + 320;
  const halfWidth = labelWidth / 2;
  const halfHeight = 220;
  const margin = 250;
  const centerX = bounds.minX + bounds.width / 2;
  const centerY = bounds.minY + bounds.height / 2;
  const xPositions = uniquePositions([
    bounds.minX + halfWidth + margin,
    centerX,
    bounds.maxX - halfWidth - margin,
  ]);
  const yPositions = uniquePositions([
    bounds.minY + halfHeight + margin,
    centerY,
    bounds.maxY - halfHeight - margin,
  ]);
  const nearbyFurniture = furniture.filter((item) => {
    const itemBounds = furnitureBounds(item);
    return item.roomId === room.id || overlapArea(itemBounds, bounds) > 0;
  });
  let best: { x: number; y: number; score: number } | null = null;
  let order = 0;

  for (const y of yPositions) {
    for (const x of xPositions) {
      const rect: LabelRect = {
        minX: x - halfWidth,
        minY: y - halfHeight,
        maxX: x + halfWidth,
        maxY: y + halfHeight,
      };
      if (!labelInsideRoom(rect, room.polygonMm)) {
        order += 1;
        continue;
      }
      let score = order * 0.01;
      for (const item of nearbyFurniture) {
        score += overlapArea(rect, expandRect(furnitureBounds(item), 90)) * 10;
      }
      const expanded = expandRect(rect, 40);
      for (const wall of walls) {
        if (
          segmentIntersectsRect(
            wall.startMm[0],
            wall.startMm[1],
            wall.endMm[0],
            wall.endMm[1],
            expanded,
          )
        ) {
          score += 1_000_000_000;
        }
      }
      if (best === null || score < best.score) {
        best = { x, y, score };
      }
      order += 1;
    }
  }

  if (best === null) {
    return { x: centerX, y: centerY + 40 };
  }
  return { x: best.x, y: best.y + 40 };
}

function uniquePositions(values: number[]): number[] {
  const sorted = [...values].sort((first, second) => first - second);
  const result: number[] = [];
  for (const value of sorted) {
    if (result.length === 0 || Math.abs(value - result.at(-1)!) > 1) {
      result.push(value);
    }
  }
  return result;
}

function labelInsideRoom(rect: LabelRect, polygon: Room['polygonMm']): boolean {
  const points: Array<[number, number]> = [
    [rect.minX, rect.minY],
    [rect.maxX, rect.minY],
    [rect.maxX, rect.maxY],
    [rect.minX, rect.maxY],
    [(rect.minX + rect.maxX) / 2, (rect.minY + rect.maxY) / 2],
  ];
  return points.every(([x, y]) => pointInPolygon(x, y, polygon));
}

function pointInPolygon(x: number, y: number, polygon: Room['polygonMm']): boolean {
  let inside = false;
  for (let index = 0, previous = polygon.length - 1; index < polygon.length; previous = index++) {
    const currentPoint = polygon[index]!;
    const previousPoint = polygon[previous]!;
    const currentX = currentPoint[0];
    const currentY = currentPoint[1];
    const previousX = previousPoint[0];
    const previousY = previousPoint[1];
    if (
      currentY > y !== previousY > y &&
      x < ((previousX - currentX) * (y - currentY)) / (previousY - currentY) + currentX
    ) {
      inside = !inside;
    }
  }
  return inside;
}

function overlapArea(first: LabelRect | Bounds, second: LabelRect | Bounds): number {
  const width = Math.max(0, Math.min(first.maxX, second.maxX) - Math.max(first.minX, second.minX));
  const height = Math.max(0, Math.min(first.maxY, second.maxY) - Math.max(first.minY, second.minY));
  return width * height;
}

function expandRect(rect: LabelRect | Bounds, amount: number): LabelRect {
  return {
    minX: rect.minX - amount,
    minY: rect.minY - amount,
    maxX: rect.maxX + amount,
    maxY: rect.maxY + amount,
  };
}

function segmentIntersectsRect(
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  rect: LabelRect,
): boolean {
  const deltaX = x2 - x1;
  const deltaY = y2 - y1;
  let near = 0;
  let far = 1;
  const checks: Array<[number, number]> = [
    [-deltaX, x1 - rect.minX],
    [deltaX, rect.maxX - x1],
    [-deltaY, y1 - rect.minY],
    [deltaY, rect.maxY - y1],
  ];
  for (const [direction, distance] of checks) {
    if (direction === 0) {
      if (distance < 0) {
        return false;
      }
      continue;
    }
    const ratio = distance / direction;
    if (direction < 0) {
      if (ratio > far) {
        return false;
      }
      near = Math.max(near, ratio);
    } else {
      if (ratio < near) {
        return false;
      }
      far = Math.min(far, ratio);
    }
  }
  return true;
}

function openingLeaf(wall: Wall, opening: Opening, rooms: Room[]): OpeningLeaf | null {
  if (opening.kind !== 'door' || opening.swing === undefined || opening.swing === null) {
    return null;
  }
  const width = opening.widthMm;
  const hingeAtEnd = opening.swing.hinge === 'end';
  const hingeX = (hingeAtEnd ? 1 : -1) * (width / 2);
  const towardOpening = hingeAtEnd ? -1 : 1;
  const angle = (clamp(opening.swing.angleDeg ?? 90, 0, 180) * Math.PI) / 180;
  const side = swingSideSign(wall, opening, rooms);
  return {
    x1: hingeX,
    y1: 0,
    x2: hingeX + towardOpening * width * Math.cos(angle),
    y2: side * width * Math.sin(angle),
  };
}

function swingSideSign(wall: Wall, opening: Opening, rooms: Room[]): number {
  const interior = interiorSideSign(wall, opening.roomId, rooms);
  return opening.swing?.side === 'exterior' ? -interior : interior;
}

function interiorSideSign(wall: Wall, roomId: string | null | undefined, rooms: Room[]): number {
  const room =
    roomId === null || roomId === undefined ? undefined : rooms.find((item) => item.id === roomId);
  if (room === undefined) {
    return 1;
  }
  const bounds = roomBounds(room);
  const centerX = (bounds.minX + bounds.maxX) / 2;
  const centerY = (bounds.minY + bounds.maxY) / 2;
  const frame = wallFrame(wall);
  const dot =
    (centerX - wall.startMm[0]) * -frame.unitY + (centerY - wall.startMm[1]) * frame.unitX;
  return dot >= 0 ? 1 : -1;
}
