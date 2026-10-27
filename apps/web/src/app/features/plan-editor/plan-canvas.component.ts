import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import type { ElementRef } from '@angular/core';

import {
  clamp,
  formatMeters,
  formatMm,
  MAX_ZOOM,
  MIN_ZOOM,
  openingCenter,
  roomBounds,
} from './plan-geometry';
import type { Furniture, Opening, Room, RotationDeg, Wall } from './plan.models';
import { PlanEditorStore } from './plan-editor.store';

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

interface WallView {
  wall: Wall;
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
  leafX: number;
  leafDirection: number;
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
  private readonly svgRef = viewChild.required<ElementRef<SVGSVGElement>>('canvas');
  private readonly activePointers = new Map<number, { x: number; y: number }>();
  private panState: PanState | null = null;
  private dragState: DragState | null = null;
  private pinchState: PinchState | null = null;
  private suppressClick = false;

  readonly zoom = signal(1);
  readonly pan = signal({ x: 0, y: 0 });
  readonly zoomPercent = computed(() => `${Math.round(this.zoom() * 100)} %`);

  protected readonly baseView = computed<ViewBox>(() => {
    const bounds = this.store.bounds();
    if (bounds === null) {
      return { x: 0, y: 0, width: 1000, height: 1000 };
    }
    const padding = Math.max(550, Math.max(bounds.width, bounds.height) * 0.04);
    return {
      x: bounds.minX - padding,
      y: bounds.minY - padding,
      width: bounds.width + padding * 2,
      height: bounds.height + padding * 2,
    };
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
      return {
        room,
        points: room.polygonMm.map((point) => `${point[0]},${point[1]}`).join(' '),
        labelX: bounds.minX + bounds.width / 2,
        labelY: bounds.minY + bounds.height / 2,
        areaM2: ((bounds.width * bounds.height) / 1_000_000).toLocaleString('es-ES', {
          maximumFractionDigits: 1,
          minimumFractionDigits: 1,
        }),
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
          leafX:
            opening.swing?.hinge === 'end' ? opening.offsetMm + opening.widthMm : opening.offsetMm,
          leafDirection: opening.swing?.hinge === 'end' ? -1 : 1,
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

  protected openingClass(kind: string): string {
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
