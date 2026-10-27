import { ChangeDetectionStrategy, Component, HostListener, inject } from '@angular/core';

import { OptimizationDialogComponent } from '../plan-workspace/optimization-dialog.component';
import { OptimizationStore } from '../plan-workspace/optimization.store';
import { WorkspaceBarComponent } from '../plan-workspace/workspace-bar.component';
import { WorkspaceStore } from '../plan-workspace/workspace.store';
import { FurnitureInspectorComponent } from './furniture-inspector.component';
import { PlanCanvasComponent } from './plan-canvas.component';
import { PlanEditorStore } from './plan-editor.store';
import { RoomPickerComponent } from './room-picker.component';

@Component({
  selector: 'app-plan-editor',
  imports: [
    FurnitureInspectorComponent,
    OptimizationDialogComponent,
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
      this.store.selectFurniture(null);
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

  protected openOptimization(): void {
    this.optimization.open();
  }

  protected closeNotice(): void {
    this.store.clearNotice();
  }

  protected resetPlan(): void {
    this.store.reset();
  }
}
