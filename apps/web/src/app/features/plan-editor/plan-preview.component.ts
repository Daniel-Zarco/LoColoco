import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { planBounds } from './plan-geometry';
import type { Furniture, PlanDocument, Room, Wall } from './plan.models';

@Component({
  selector: 'app-plan-preview',
  templateUrl: './plan-preview.component.html',
  styleUrl: './plan-preview.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PlanPreviewComponent {
  readonly plan = input.required<PlanDocument>();
  readonly highlightIds = input<ReadonlySet<string>>(new Set<string>());
  readonly label = input('Vista previa del plano');
  readonly compact = input(false);

  protected readonly viewBox = computed(() => {
    const bounds = planBounds(this.plan());
    const padding = 350;
    return [
      bounds.minX - padding,
      bounds.minY - padding,
      bounds.width + padding * 2,
      bounds.height + padding * 2,
    ].join(' ');
  });

  protected points(room: Room): string {
    return room.polygonMm.map((point) => `${point[0]},${point[1]}`).join(' ');
  }

  protected wallLine(wall: Wall): string {
    return `${wall.startMm[0]},${wall.startMm[1]} ${wall.endMm[0]},${wall.endMm[1]}`;
  }

  protected furnitureTransform(furniture: Furniture): string {
    return `translate(${furniture.pose.centerMm[0]} ${furniture.pose.centerMm[1]}) rotate(${furniture.pose.rotationDeg})`;
  }

  protected highlighted(furniture: Furniture): boolean {
    return this.highlightIds().has(furniture.id);
  }

  protected labelText(furniture: Furniture): string {
    const text = furniture.label;
    return text.length > 22 ? `${text.slice(0, 21)}…` : text;
  }
}
