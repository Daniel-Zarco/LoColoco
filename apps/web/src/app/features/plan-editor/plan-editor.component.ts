import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  HostListener,
  inject,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import type { ElementRef } from '@angular/core';

import { OptimizationDialogComponent } from '../plan-workspace/optimization-dialog.component';
import { OptimizationStore } from '../plan-workspace/optimization.store';
import { WorkspaceBarComponent } from '../plan-workspace/workspace-bar.component';
import { WorkspaceStore } from '../plan-workspace/workspace.store';
import { Plan3dComponent } from '../plan-3d/plan-3d.component';
import { FurnitureInspectorComponent } from './furniture-inspector.component';
import { PlanCanvasComponent } from './plan-canvas.component';
import { PlanEditorStore } from './plan-editor.store';
import { RoomPickerComponent } from './room-picker.component';

@Component({
  selector: 'app-plan-editor',
  imports: [
    FurnitureInspectorComponent,
    OptimizationDialogComponent,
    Plan3dComponent,
    PlanCanvasComponent,
    RoomPickerComponent,
    WorkspaceBarComponent,
  ],
  templateUrl: './plan-editor.component.html',
  styleUrl: './plan-editor.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PlanEditorComponent {
  protected readonly store = inject(PlanEditorStore);
  protected readonly workspace = inject(WorkspaceStore);
  protected readonly optimization = inject(OptimizationStore);
  protected readonly leftPanelOpen = signal(!isCompactViewport());
  protected readonly compactViewport = signal(isCompactViewport());
  protected readonly viewMode = signal<'2d' | '3d'>('2d');
  protected readonly phoneViewport = signal(isPhoneViewport());
  protected readonly planTitle = computed(
    () => this.workspace.selectedPlan()?.name ?? this.store.plan()?.name ?? 'Plano',
  );
  protected readonly canvasSafeTop = computed(() => (this.compactViewport() ? 104 : 64));
  protected readonly canvasSafeBottom = computed(() =>
    this.phoneViewport() && this.store.selectedFurniture() !== null ? 276 : 0,
  );
  private readonly spacesToggle = viewChild<ElementRef<HTMLButtonElement>>('spacesToggle');
  private readonly spacesDrawer = viewChild<ElementRef<HTMLElement>>('spacesDrawer');

  constructor() {
    effect(() => {
      this.store.documentEpoch();
      untracked(() => this.leftPanelOpen.set(!this.compactViewport()));
    });

    effect((onCleanup) => {
      const notice = this.store.notice();
      if (notice === null || notice.kind === 'warning' || notice.kind === 'error') {
        return;
      }
      const timeout = setTimeout(
        () => this.store.clearNotice(),
        notice.kind === 'success' ? 5_000 : 4_000,
      );
      onCleanup(() => clearTimeout(timeout));
    });
  }

  @HostListener('window:resize')
  protected onViewportChange(): void {
    const compact = isCompactViewport();
    const phone = isPhoneViewport();
    if (phone !== this.phoneViewport()) {
      this.phoneViewport.set(phone);
    }
    if (compact !== this.compactViewport()) {
      this.compactViewport.set(compact);
      this.leftPanelOpen.set(!compact);
    }
  }

  @HostListener('document:keydown', ['$event'])
  protected onDocumentKeydown(event: KeyboardEvent): void {
    const target = event.target as HTMLElement | null;
    const isFormField =
      target?.tagName === 'INPUT' ||
      target?.tagName === 'TEXTAREA' ||
      target?.tagName === 'SELECT' ||
      target?.isContentEditable === true;
    if (isFormField) {
      return;
    }
    const command = event.ctrlKey || event.metaKey;
    if (command && event.key.toLowerCase() === 'z') {
      event.preventDefault();
      if (event.shiftKey) {
        this.store.redo();
      } else {
        this.store.undo();
      }
      return;
    }
    if (command && event.key.toLowerCase() === 'y') {
      event.preventDefault();
      this.store.redo();
      return;
    }
    if (event.key === 'Escape') {
      if (this.compactViewport() && this.leftPanelOpen()) {
        this.closeLeftPanel();
      } else {
        this.store.selectFurniture(null);
      }
      return;
    }
    if (event.key === 'Delete' || event.key === 'Backspace') {
      if (this.store.selectedFurniture() !== null) {
        event.preventDefault();
        this.store.setNotice('info', 'No se pueden añadir ni eliminar muebles en el MVP.');
      }
      return;
    }
    if (this.store.selectedFurniture() === null) {
      return;
    }
    const step = event.shiftKey ? 250 : 50;
    switch (event.key) {
      case 'ArrowLeft':
        event.preventDefault();
        this.store.nudgeSelected(-step, 0);
        break;
      case 'ArrowRight':
        event.preventDefault();
        this.store.nudgeSelected(step, 0);
        break;
      case 'ArrowUp':
        event.preventDefault();
        this.store.nudgeSelected(0, -step);
        break;
      case 'ArrowDown':
        event.preventDefault();
        this.store.nudgeSelected(0, step);
        break;
      case 'r':
      case 'R':
        event.preventDefault();
        this.store.rotateSelected(event.shiftKey ? -1 : 1);
        break;
      case 'l':
      case 'L':
        event.preventDefault();
        this.store.toggleLock();
        break;
      default:
        break;
    }
  }

  @HostListener('window:beforeunload', ['$event'])
  protected onBeforeUnload(event: BeforeUnloadEvent): void {
    if (!this.store.hasChanges() && !this.optimization.isRunning()) {
      return;
    }
    event.preventDefault();
    event.returnValue = '';
  }

  protected setViewMode(mode: '2d' | '3d'): void {
    if (mode === this.viewMode()) {
      return;
    }
    this.viewMode.set(mode);
    if (mode === '3d' && this.compactViewport() && this.leftPanelOpen()) {
      this.closeLeftPanel();
    }
  }

  protected openLeftPanel(): void {
    this.leftPanelOpen.set(true);
    setTimeout(() =>
      this.spacesDrawer()?.nativeElement.querySelector<HTMLElement>('.panel-close')?.focus(),
    );
  }

  protected closeLeftPanel(): void {
    this.leftPanelOpen.set(false);
    setTimeout(() => this.spacesToggle()?.nativeElement.focus());
  }

  protected closeNotice(): void {
    this.store.clearNotice();
  }
}

function isCompactViewport(): boolean {
  if (typeof window === 'undefined') {
    return false;
  }
  if (typeof window.matchMedia === 'function') {
    return window.matchMedia('(max-width: 1100px)').matches;
  }
  return window.innerWidth <= 1100;
}

function isPhoneViewport(): boolean {
  if (typeof window === 'undefined') {
    return false;
  }
  if (typeof window.matchMedia === 'function') {
    return window.matchMedia('(max-width: 700px)').matches;
  }
  return window.innerWidth <= 700;
}
