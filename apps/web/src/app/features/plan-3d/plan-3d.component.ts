import { NgTemplateOutlet } from '@angular/common';
import {
  afterNextRender,
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  input,
  output,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

import type { Furniture, PlanDocument } from '../plan-editor/plan.models';
import { PlanEditorStore } from '../plan-editor/plan-editor.store';
import { planToWorld, rotationYFromPlanDegrees } from './plan-3d-geometry';
import {
  dragCenterMm,
  furnitureIdFromObject,
  pointerMoved,
  structuralSignature,
  worldToPlanMm,
} from './plan-3d-interaction';
import { Plan3dSceneService } from './plan-3d-scene.service';
import type {
  Plan3dSceneStats,
  WallGroupHandle,
  WallMaterialHandle,
} from './plan-3d-scene.service';

type CameraMode = 'isometric' | 'top';
type WallMode = 'smart' | 'full' | 'none';

interface Viewer3dStats extends Plan3dSceneStats {
  buildMs: number;
  drawCalls: number;
  triangles: number;
  memoryGeometries: number;
  memoryTextures: number;
}

interface FurnitureDragState {
  pointerId: number;
  furnitureId: string;
  offsetXMm: number;
  offsetYMm: number;
  startClientX: number;
  startClientY: number;
  moved: boolean;
}

const ISOMETRIC_DIRECTION = new THREE.Vector3(1, 1, 1).normalize();
const ISOMETRIC_UP = new THREE.Vector3(0, 1, 0);
const TOP_DIRECTION = new THREE.Vector3(0, 1, 0.0001).normalize();
const TOP_UP = new THREE.Vector3(0, 0, -1);

@Component({
  selector: 'app-plan-3d',
  imports: [NgTemplateOutlet],
  templateUrl: './plan-3d.component.html',
  styleUrl: './plan-3d.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Plan3dComponent {
  readonly plan = input.required<PlanDocument>();
  readonly readOnlyView = input(false);
  readonly toolbarBelow = input(false);
  readonly highlightIds = input<ReadonlySet<string>>(new Set<string>());
  readonly exit2d = output<void>();
  protected readonly canvasRef = viewChild.required<ElementRef<HTMLCanvasElement>>('canvas');
  protected readonly unsupported = signal(false);
  protected readonly loading = signal(true);
  protected readonly viewMode = signal<CameraMode>('isometric');
  protected readonly wallMode = signal<WallMode>('smart');
  protected readonly stats = signal<Viewer3dStats | null>(null);
  protected readonly dragging = signal(false);
  protected readonly rebuildCount = signal(0);
  protected readonly transformUpdateCount = signal(0);

  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly store = inject(PlanEditorStore);
  protected readonly selectedFurnitureId = this.store.selectedFurnitureId;
  protected readonly layers = this.store.layers;
  private readonly destroyRef = inject(DestroyRef);
  private readonly sceneService = inject(Plan3dSceneService);
  private readonly initialized = signal(false);
  private renderer: THREE.WebGLRenderer | null = null;
  private scene: THREE.Scene | null = null;
  private camera: THREE.OrthographicCamera | null = null;
  private controls: OrbitControls | null = null;
  private modelRoot: THREE.Group | null = null;
  private modelBounds: THREE.Box3 | null = null;
  private directionalLight: THREE.DirectionalLight | null = null;
  private resizeObserver: ResizeObserver | null = null;
  private frameId: number | null = null;
  private metricsCaptured = false;
  private renderedFrames = 0;
  private viewport = { width: 1, height: 1 };
  private wallGroups: WallGroupHandle[] = [];
  private readonly wallFactors = new Map<string, number>();
  private furnitureRoot: THREE.Group | null = null;
  private readonly furnitureGroups = new Map<string, THREE.Group>();
  private structureSignature = '';
  private lastOpeningsLayer = true;
  private controlsKeyboardEnabled = false;
  private dragState: FurnitureDragState | null = null;
  private readonly raycaster = new THREE.Raycaster();
  private readonly pointerNdc = new THREE.Vector2();
  private readonly groundPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  private readonly dragPoint = new THREE.Vector3();
  private readonly pointerDownHandler = (event: PointerEvent): void =>
    this.onCanvasPointerDown(event);
  private readonly pointerMoveHandler = (event: PointerEvent): void =>
    this.onCanvasPointerMove(event);
  private readonly pointerUpHandler = (event: PointerEvent): void => this.onCanvasPointerUp(event);
  private readonly pointerCancelHandler = (event: PointerEvent): void =>
    this.onCanvasPointerCancel(event);
  private readonly contextLostHandler = (event: Event): void => {
    event.preventDefault();
    this.unsupported.set(true);
    this.loading.set(false);
    this.stopRenderLoop();
  };

  constructor() {
    effect(() => {
      const plan = this.plan();
      if (this.initialized()) {
        untracked(() => this.syncPlan(plan));
      }
    });

    effect(() => {
      const selectedId = this.store.selectedFurnitureId();
      const readOnlyView = this.readOnlyView();
      const highlightIds = this.highlightIds();
      if (!this.initialized()) {
        return;
      }
      if (readOnlyView) {
        this.updateHighlights(highlightIds);
        this.setControlKeyboard(true);
        return;
      }
      this.updateSelection(selectedId);
      this.setControlKeyboard(selectedId === null);
    });

    effect(() => {
      this.store.documentEpoch();
      if (!this.initialized() || this.readOnlyView()) {
        return;
      }
      untracked(() => {
        this.cancelActiveDrag();
        this.wallMode.set('smart');
        this.updateWallModes(1);
      });
    });

    effect(() => {
      const showOpenings = this.store.layers().openings;
      const furnitureVisible = this.store.layers().furniture;
      if (!this.initialized() || this.readOnlyView()) {
        return;
      }
      untracked(() => {
        if (showOpenings !== this.lastOpeningsLayer) {
          this.lastOpeningsLayer = showOpenings;
          this.rebuild(this.plan(), false);
          return;
        }
        this.applyLayerVisibility();
        if (!furnitureVisible) {
          this.store.selectFurniture(null);
        }
        this.updateWallModes(1);
      });
    });

    afterNextRender(() => {
      if (!supportsWebGL()) {
        this.unsupported.set(true);
        this.loading.set(false);
        return;
      }
      const canvas = this.canvasRef().nativeElement;
      try {
        this.initializeScene(canvas);
      } catch {
        this.unsupported.set(true);
        this.loading.set(false);
        return;
      }
      this.initialized.set(true);
      this.setControlKeyboard(this.readOnlyView() || this.store.selectedFurnitureId() === null);
      this.resize();
      this.startRenderLoop();
      this.destroyRef.onDestroy(() => this.destroy());
    });
  }

  protected setView(mode: CameraMode): void {
    this.viewMode.set(mode);
    if (mode === 'top') {
      this.fitCamera(TOP_DIRECTION, TOP_UP);
    } else {
      this.fitCamera(ISOMETRIC_DIRECTION, ISOMETRIC_UP);
    }
    this.updateWallModes(1);
  }

  protected resetView(): void {
    this.setView(this.viewMode());
  }

  protected setWallMode(mode: WallMode): void {
    this.wallMode.set(mode);
    if (this.renderer !== null) {
      this.renderer.shadowMap.needsUpdate = true;
    }
    this.updateWallModes(1);
  }

  protected returnTo2d(): void {
    this.exit2d.emit();
  }

  private initializeScene(canvas: HTMLCanvasElement): void {
    const renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: false,
      powerPreference: 'high-performance',
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.06;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.shadowMap.autoUpdate = false;
    renderer.domElement.addEventListener('webglcontextlost', this.contextLostHandler);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xf3f1eb);
    scene.add(new THREE.HemisphereLight(0xfff8ec, 0x789097, 1.45));
    scene.add(new THREE.AmbientLight(0xffffff, 0.34));
    const directional = new THREE.DirectionalLight(0xffefcf, 1.9);
    directional.castShadow = true;
    directional.shadow.mapSize.set(2048, 2048);
    directional.shadow.bias = -0.0004;
    directional.shadow.normalBias = 0.02;
    directional.shadow.radius = 2.5;
    directional.shadow.intensity = 0.62;
    scene.add(directional);
    scene.add(directional.target);

    const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 200);
    camera.position.copy(ISOMETRIC_DIRECTION).multiplyScalar(20);
    camera.up.copy(ISOMETRIC_UP);
    camera.lookAt(0, 0, 0);

    canvas.addEventListener('pointerdown', this.pointerDownHandler);
    canvas.addEventListener('pointermove', this.pointerMoveHandler);
    canvas.addEventListener('pointerup', this.pointerUpHandler);
    canvas.addEventListener('pointercancel', this.pointerCancelHandler);

    const controls = new OrbitControls(camera, canvas);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.screenSpacePanning = true;
    controls.minZoom = 0.35;
    controls.maxZoom = 4;
    controls.zoomSpeed = 0.9;
    controls.rotateSpeed = 0.65;
    controls.panSpeed = 0.8;

    this.renderer = renderer;
    this.scene = scene;
    this.camera = camera;
    this.controls = controls;
    this.directionalLight = directional;
    if (typeof ResizeObserver !== 'undefined') {
      this.resizeObserver = new ResizeObserver(() => this.resize());
      this.resizeObserver.observe(this.host.nativeElement);
    }
  }

  private syncPlan(plan: PlanDocument): void {
    const signature = structuralSignature(plan);
    if (signature !== this.structureSignature) {
      this.rebuild(plan);
      return;
    }
    this.updateFurnitureTransforms(plan);
  }

  private rebuild(plan: PlanDocument, refit = true): void {
    if (this.scene === null || this.renderer === null) {
      return;
    }
    this.cancelActiveDrag();
    const startedAt = performance.now();
    if (this.modelRoot !== null) {
      this.scene.remove(this.modelRoot);
      this.sceneService.dispose(this.modelRoot);
    }
    const showOpenings = this.readOnlyView() || this.store.layers().openings;
    const build = this.sceneService.build(plan, { showOpenings });
    const buildMs = Math.round((performance.now() - startedAt) * 10) / 10;
    this.modelRoot = build.root;
    this.modelBounds = build.bounds;
    this.wallGroups = build.wallGroups;
    this.wallFactors.clear();
    const furnitureRoot = build.root.getObjectByName('furniture');
    this.furnitureRoot = furnitureRoot instanceof THREE.Group ? furnitureRoot : null;
    this.furnitureGroups.clear();
    for (const item of plan.furniture) {
      const group = build.root.getObjectByName(`furniture:${item.id}`);
      if (group instanceof THREE.Group) {
        this.furnitureGroups.set(item.id, group);
      }
    }
    this.lastOpeningsLayer = this.store.layers().openings;
    this.structureSignature = structuralSignature(plan);
    this.scene.add(build.root);
    this.applyLayerVisibility();
    this.configureLighting(build.bounds);
    this.metricsCaptured = false;
    this.renderedFrames = 0;
    this.rebuildCount.update((count) => count + 1);
    if (this.renderer !== null) {
      this.renderer.shadowMap.needsUpdate = true;
    }
    this.stats.set({
      ...build.stats,
      buildMs,
      drawCalls: 0,
      triangles: 0,
      memoryGeometries: 0,
      memoryTextures: 0,
    });
    this.loading.set(false);
    this.updateFurnitureTransforms(plan);
    if (refit) {
      this.setView(this.viewMode());
    } else {
      this.updateWallModes(1);
    }
  }

  private applyLayerVisibility(): void {
    if (this.modelRoot === null) {
      return;
    }
    const readOnlyView = this.readOnlyView();
    const layers = this.store.layers();
    if (this.furnitureRoot !== null) {
      this.furnitureRoot.visible = readOnlyView || layers.furniture;
    }
    this.modelRoot.traverse((object) => {
      if (object.name.startsWith('opening:')) {
        object.visible = readOnlyView || layers.openings;
      }
    });
  }

  private updateFurnitureTransforms(plan: PlanDocument): void {
    const readOnlyView = this.readOnlyView();
    const selectedId = readOnlyView ? null : this.store.selectedFurnitureId();
    const highlightIds = this.highlightIds();
    for (const item of plan.furniture) {
      const group = this.furnitureGroups.get(item.id);
      if (group === undefined) {
        continue;
      }
      const center = planToWorld(item.pose.centerMm[0], item.pose.centerMm[1], 0);
      group.position.set(center.x, 0, center.z);
      group.rotation.y = rotationYFromPlanDegrees(item.pose.rotationDeg);
      group.userData['locked'] = item.locked;
      const lockOutline = group.getObjectByName('locked-outline');
      if (lockOutline !== undefined) {
        lockOutline.visible = item.locked;
      }
      const selectionOutline = group.getObjectByName('selected-outline');
      if (selectionOutline !== undefined) {
        selectionOutline.visible = readOnlyView
          ? highlightIds.has(item.id)
          : item.id === selectedId;
      }
    }
    this.transformUpdateCount.update((count) => count + 1);
    if (this.renderer !== null) {
      this.renderer.shadowMap.needsUpdate = true;
    }
  }

  private updateSelection(selectedId: string | null): void {
    for (const group of this.furnitureGroups.values()) {
      const selectionOutline = group.getObjectByName('selected-outline');
      if (selectionOutline !== undefined) {
        selectionOutline.visible = group.userData['furnitureId'] === selectedId;
      }
    }
  }

  private updateHighlights(highlightIds: ReadonlySet<string>): void {
    for (const group of this.furnitureGroups.values()) {
      const selectionOutline = group.getObjectByName('selected-outline');
      if (selectionOutline !== undefined) {
        const furnitureId = group.userData['furnitureId'];
        selectionOutline.visible = typeof furnitureId === 'string' && highlightIds.has(furnitureId);
      }
    }
  }

  private setControlKeyboard(enabled: boolean): void {
    if (this.controls === null) {
      return;
    }
    if (enabled && !this.controlsKeyboardEnabled) {
      this.controls.listenToKeyEvents(this.canvasRef().nativeElement);
      this.controlsKeyboardEnabled = true;
    } else if (!enabled && this.controlsKeyboardEnabled) {
      this.controls.stopListenToKeyEvents();
      this.controlsKeyboardEnabled = false;
    }
  }

  private onCanvasPointerDown(event: PointerEvent): void {
    if (
      this.readOnlyView() ||
      !this.store.layers().furniture ||
      event.button !== 0 ||
      this.camera === null ||
      this.furnitureRoot === null
    ) {
      return;
    }
    const furnitureId = this.pickFurniture(event);
    if (furnitureId === null) {
      return;
    }
    this.store.selectFurniture(furnitureId);
    const item = this.currentFurniture(furnitureId);
    if (item === null || item.locked || this.store.readOnly()) {
      return;
    }
    const started = this.store.beginDrag(furnitureId);
    if (!started.ok) {
      return;
    }
    const ground = this.groundPoint(event);
    if (ground === null) {
      this.store.cancelDrag();
      return;
    }
    const planPoint = worldToPlanMm(ground);
    this.dragState = {
      pointerId: event.pointerId,
      furnitureId,
      offsetXMm: item.pose.centerMm[0] - planPoint.x,
      offsetYMm: item.pose.centerMm[1] - planPoint.y,
      startClientX: event.clientX,
      startClientY: event.clientY,
      moved: false,
    };
    this.dragging.set(true);
    if (this.controls !== null) {
      this.controls.enabled = false;
    }
    this.canvasRef().nativeElement.setPointerCapture?.(event.pointerId);
    event.preventDefault();
    event.stopPropagation();
  }

  private onCanvasPointerMove(event: PointerEvent): void {
    const drag = this.dragState;
    if (drag === null || drag.pointerId !== event.pointerId) {
      return;
    }
    if (
      !drag.moved &&
      !pointerMoved(drag.startClientX, drag.startClientY, event.clientX, event.clientY)
    ) {
      event.preventDefault();
      return;
    }
    drag.moved = true;
    const ground = this.groundPoint(event);
    if (ground === null) {
      return;
    }
    const center = dragCenterMm(ground, drag.offsetXMm, drag.offsetYMm);
    this.store.dragTo(center[0], center[1]);
    event.preventDefault();
  }

  private onCanvasPointerUp(event: PointerEvent): void {
    if (this.dragState === null || this.dragState.pointerId !== event.pointerId) {
      return;
    }
    this.store.endDrag();
    this.finishDrag(event.pointerId);
    event.preventDefault();
  }

  private onCanvasPointerCancel(event: PointerEvent): void {
    if (this.dragState === null || this.dragState.pointerId !== event.pointerId) {
      return;
    }
    this.store.cancelDrag();
    this.finishDrag(event.pointerId);
  }

  private finishDrag(pointerId: number): void {
    const canvas = this.canvasRef().nativeElement;
    if (canvas.hasPointerCapture?.(pointerId) === true) {
      canvas.releasePointerCapture(pointerId);
    }
    this.dragState = null;
    this.dragging.set(false);
    if (this.controls !== null) {
      this.controls.enabled = true;
    }
  }

  private pickFurniture(event: PointerEvent): string | null {
    if (this.camera === null || this.furnitureRoot === null) {
      return null;
    }
    const rect = this.canvasRef().nativeElement.getBoundingClientRect();
    this.pointerNdc.set(
      ((event.clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1,
      -((event.clientY - rect.top) / Math.max(1, rect.height)) * 2 + 1,
    );
    this.raycaster.setFromCamera(this.pointerNdc, this.camera);
    const hits = this.raycaster.intersectObject(this.furnitureRoot, true);
    for (const hit of hits) {
      const furnitureId = furnitureIdFromObject(hit.object, this.furnitureRoot);
      if (furnitureId !== null) {
        return furnitureId;
      }
    }
    return null;
  }

  private groundPoint(event: PointerEvent): THREE.Vector3 | null {
    if (this.camera === null) {
      return null;
    }
    const rect = this.canvasRef().nativeElement.getBoundingClientRect();
    this.pointerNdc.set(
      ((event.clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1,
      -((event.clientY - rect.top) / Math.max(1, rect.height)) * 2 + 1,
    );
    this.raycaster.setFromCamera(this.pointerNdc, this.camera);
    return this.raycaster.ray.intersectPlane(this.groundPlane, this.dragPoint);
  }

  private currentFurniture(id: string): Furniture | null {
    return this.store.plan()?.furniture.find((item) => item.id === id) ?? null;
  }

  private cancelActiveDrag(): void {
    if (this.dragState !== null) {
      this.store.cancelDrag();
      this.finishDrag(this.dragState.pointerId);
    }
  }

  private updateWallModes(step = 0.16): void {
    if (
      this.camera === null ||
      this.controls === null ||
      this.modelBounds === null ||
      this.wallGroups.length === 0
    ) {
      return;
    }
    const mode = this.wallMode();
    const wallsVisible = this.readOnlyView() || this.store.layers().walls;
    if (!wallsVisible || mode === 'none') {
      for (const handle of this.wallGroups) {
        handle.group.visible = false;
      }
      return;
    }
    let directionX = 0;
    let directionZ = 0;
    let hasDirection = false;
    if (mode === 'smart') {
      const direction = this.camera.position.clone().sub(this.controls.target);
      direction.y = 0;
      const length = Math.hypot(direction.x, direction.z);
      if (length > 0.08) {
        directionX = direction.x / length;
        directionZ = direction.z / length;
        hasDirection = true;
      }
    }
    const center = this.modelBounds.getCenter(new THREE.Vector3());
    const size = this.modelBounds.getSize(new THREE.Vector3());
    const radius = Math.max(1, Math.hypot(size.x, size.z) / 2);
    for (const handle of this.wallGroups) {
      handle.group.visible = true;
      let target = 1;
      if (hasDirection) {
        const projection =
          ((handle.center.x - center.x) * directionX + (handle.center.z - center.z) * directionZ) /
          radius;
        target = smartWallFactor(projection);
      }
      const current = this.wallFactors.get(handle.id) ?? 1;
      const next = step >= 1 ? target : current + (target - current) * step;
      this.wallFactors.set(handle.id, next);
      applyWallMaterials(handle.materials, next);
    }
  }

  private configureLighting(bounds: THREE.Box3): void {
    if (this.directionalLight === null || bounds.isEmpty()) {
      return;
    }
    const size = bounds.getSize(new THREE.Vector3());
    const center = bounds.getCenter(new THREE.Vector3());
    const radius = Math.max(1, size.length() / 2);
    this.directionalLight.position.set(
      center.x + radius * 1.2,
      center.y + radius * 2.4,
      center.z + radius * 1.1,
    );
    this.directionalLight.target.position.copy(center);
    this.directionalLight.target.updateMatrixWorld();
    const shadowCamera = this.directionalLight.shadow.camera as THREE.OrthographicCamera;
    shadowCamera.left = -radius * 1.6;
    shadowCamera.right = radius * 1.6;
    shadowCamera.top = radius * 1.6;
    shadowCamera.bottom = -radius * 1.6;
    shadowCamera.near = 0.1;
    shadowCamera.far = radius * 7;
    shadowCamera.updateProjectionMatrix();
  }

  private fitCamera(direction: THREE.Vector3, up: THREE.Vector3): void {
    if (this.camera === null || this.controls === null || this.modelBounds === null) {
      return;
    }
    const bounds = this.modelBounds;
    if (bounds.isEmpty()) {
      return;
    }
    const camera = this.camera;
    const center = bounds.getCenter(new THREE.Vector3());
    const size = bounds.getSize(new THREE.Vector3());
    const radius = Math.max(1, size.length() / 2);
    camera.up.copy(up);
    camera.position.copy(center).addScaledVector(direction, radius * 4 + 2);
    camera.lookAt(center);
    camera.updateMatrixWorld(true);
    camera.matrixWorldInverse.copy(camera.matrixWorld).invert();

    let minimumX = Number.POSITIVE_INFINITY;
    let maximumX = Number.NEGATIVE_INFINITY;
    let minimumY = Number.POSITIVE_INFINITY;
    let maximumY = Number.NEGATIVE_INFINITY;
    for (const x of [bounds.min.x, bounds.max.x]) {
      for (const y of [bounds.min.y, bounds.max.y]) {
        for (const z of [bounds.min.z, bounds.max.z]) {
          const projected = new THREE.Vector3(x, y, z).applyMatrix4(camera.matrixWorldInverse);
          minimumX = Math.min(minimumX, projected.x);
          maximumX = Math.max(maximumX, projected.x);
          minimumY = Math.min(minimumY, projected.y);
          maximumY = Math.max(maximumY, projected.y);
        }
      }
    }
    const aspect = this.viewport.width / Math.max(1, this.viewport.height);
    const margin = 1.12;
    let halfWidth = Math.max(0.5, ((maximumX - minimumX) / 2) * margin);
    let halfHeight = Math.max(0.5, ((maximumY - minimumY) / 2) * margin);
    if (halfWidth / halfHeight > aspect) {
      halfHeight = halfWidth / aspect;
    } else {
      halfWidth = halfHeight * aspect;
    }
    camera.left = -halfWidth;
    camera.right = halfWidth;
    camera.top = halfHeight;
    camera.bottom = -halfHeight;
    camera.near = 0.1;
    camera.far = radius * 12 + 10;
    camera.zoom = 1;
    camera.updateProjectionMatrix();
    this.controls.target.copy(center);
    this.controls.update();
  }

  private resize(): void {
    if (this.renderer === null) {
      return;
    }
    const rect = this.host.nativeElement.getBoundingClientRect();
    const width = Math.max(1, Math.floor(rect.width));
    const height = Math.max(1, Math.floor(rect.height));
    this.viewport = { width, height };
    this.renderer.setSize(width, height, false);
    const direction = this.viewMode() === 'top' ? TOP_DIRECTION : ISOMETRIC_DIRECTION;
    const up = this.viewMode() === 'top' ? TOP_UP : ISOMETRIC_UP;
    this.fitCamera(direction, up);
  }

  private startRenderLoop(): void {
    const render = (): void => {
      this.frameId = requestAnimationFrame(render);
      this.controls?.update();
      this.updateWallModes();
      if (this.renderer !== null && this.scene !== null && this.camera !== null) {
        this.renderer.render(this.scene, this.camera);
        this.renderedFrames += 1;
        if (!this.metricsCaptured && this.renderedFrames > 2) {
          this.metricsCaptured = true;
          const info = this.renderer.info.render;
          const memory = this.renderer.info.memory;
          this.stats.update((current) =>
            current === null
              ? current
              : {
                  ...current,
                  drawCalls: info.calls,
                  triangles: info.triangles,
                  memoryGeometries: memory.geometries,
                  memoryTextures: memory.textures,
                },
          );
        }
      }
    };
    this.frameId = requestAnimationFrame(render);
  }

  private stopRenderLoop(): void {
    if (this.frameId !== null) {
      cancelAnimationFrame(this.frameId);
      this.frameId = null;
    }
  }

  private destroy(): void {
    this.cancelActiveDrag();
    this.stopRenderLoop();
    this.resizeObserver?.disconnect();
    this.controls?.dispose();
    const canvas = this.renderer?.domElement;
    canvas?.removeEventListener('webglcontextlost', this.contextLostHandler);
    canvas?.removeEventListener('pointerdown', this.pointerDownHandler);
    canvas?.removeEventListener('pointermove', this.pointerMoveHandler);
    canvas?.removeEventListener('pointerup', this.pointerUpHandler);
    canvas?.removeEventListener('pointercancel', this.pointerCancelHandler);
    if (this.modelRoot !== null) {
      this.sceneService.dispose(this.modelRoot);
      this.modelRoot = null;
    }
    this.renderer?.dispose();
    this.renderer?.forceContextLoss();
    this.renderer = null;
    this.scene = null;
    this.camera = null;
    this.controls = null;
    this.wallGroups = [];
    this.wallFactors.clear();
    this.furnitureGroups.clear();
    this.furnitureRoot = null;
  }
}

function smartWallFactor(projection: number): number {
  const faded = 0.14;
  const near = 0.3;
  const far = 0.12;
  if (projection >= near) {
    return faded;
  }
  if (projection <= far) {
    return 1;
  }
  const amount = (near - projection) / (near - far);
  return faded + (1 - faded) * amount;
}

function applyWallMaterials(materials: WallMaterialHandle[], factor: number): void {
  for (const entry of materials) {
    const material = entry.material;
    material.opacity = entry.baseOpacity * Math.max(0.02, factor);
    const transparent = entry.baseTransparent || factor < 0.995;
    if (material.transparent !== transparent) {
      material.transparent = transparent;
      material.needsUpdate = true;
    }
    material.depthWrite = entry.baseDepthWrite && factor > 0.86;
  }
}

function supportsWebGL(): boolean {
  if (typeof document === 'undefined') {
    return false;
  }
  try {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('webgl2') ?? canvas.getContext('webgl');
    context?.getExtension('WEBGL_lose_context')?.loseContext();
    return context !== null;
  } catch {
    return false;
  }
}
