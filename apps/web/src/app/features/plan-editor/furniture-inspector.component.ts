import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';

import { formatMm } from './plan-geometry';
import type { EditorDimensionField, ValidationIssue } from './plan.models';
import { PlanEditorStore } from './plan-editor.store';

@Component({
  selector: 'app-furniture-inspector',
  templateUrl: './furniture-inspector.component.html',
  styleUrl: './furniture-inspector.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class FurnitureInspectorComponent {
  protected readonly store = inject(PlanEditorStore);

  protected readonly selectedRoomName = computed(() => {
    const furniture = this.store.selectedFurniture();
    return (
      this.store.rooms().find((room) => room.id === furniture?.roomId)?.name ?? 'Sin habitación'
    );
  });

  protected readonly ceilingHeight = computed(() => {
    const furniture = this.store.selectedFurniture();
    return (
      this.store.rooms().find((room) => room.id === furniture?.roomId)?.ceilingHeightMm ?? 10_000
    );
  });

  protected rotate(direction: 1 | -1): void {
    this.store.rotateSelected(direction);
  }

  protected nudge(deltaX: number, deltaY: number): void {
    this.store.nudgeSelected(deltaX, deltaY);
  }

  protected toggleLock(): void {
    this.store.toggleLock();
  }

  protected closePanel(): void {
    this.store.selectFurniture(null);
  }

  protected dimensionValue(field: EditorDimensionField): number {
    const furniture = this.store.selectedFurniture();
    if (furniture === null) {
      return 0;
    }
    return field === 'heightMm' ? furniture.heightMm : furniture.pose[field];
  }

  protected onDimensionChange(field: EditorDimensionField, event: Event): void {
    const input = event.target as HTMLInputElement;
    const result = this.store.updateDimension(field, Number(input.value));
    if (!result.ok) {
      input.value = String(this.dimensionValue(field));
    }
  }

  protected mm(value: number): string {
    return formatMm(value);
  }

  protected issueTone(issue: ValidationIssue): string {
    return issue.severity === 'error' ? 'issue-error' : 'issue-warning';
  }
}
