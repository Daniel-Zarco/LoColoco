import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';

import type { PlanVersionDto } from '../../core/api/api.models';
import { PlanEditorStore } from '../plan-editor/plan-editor.store';
import { WorkspaceStore } from './workspace.store';

@Component({
  selector: 'app-workspace-bar',
  templateUrl: './workspace-bar.component.html',
  styleUrl: './workspace-bar.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WorkspaceBarComponent {
  protected readonly workspace = inject(WorkspaceStore);
  protected readonly editor = inject(PlanEditorStore);

  protected readonly history = computed(() => [...this.workspace.versions()].reverse());
  protected readonly canSave = computed(
    () => this.workspace.canSave() && this.editor.hasChanges() && !this.workspace.busy(),
  );
  protected readonly saveState = computed<{ label: string; tone: string }>(() => {
    if (this.workspace.mode() === 'demo') {
      return { label: 'Demo local', tone: 'demo' };
    }
    if (this.editor.readOnly()) {
      return { label: 'Solo lectura', tone: 'readonly' };
    }
    if (this.workspace.busy()) {
      return { label: 'Procesando…', tone: 'busy' };
    }
    if (this.editor.hasChanges()) {
      return { label: 'Cambios sin guardar', tone: 'dirty' };
    }
    return {
      label: this.workspace.activeVersion() === null ? 'Sin versión' : 'Guardado',
      tone: 'saved',
    };
  });

  protected changeProject(event: Event): void {
    const select = event.target as HTMLSelectElement;
    if (select.value.length > 0) {
      this.workspace.selectProject(select.value).subscribe((loaded) => {
        if (!loaded) {
          select.value = this.workspace.selectedProjectId() ?? '';
        }
      });
    }
  }

  protected changePlan(event: Event): void {
    const select = event.target as HTMLSelectElement;
    if (select.value.length > 0) {
      this.workspace.selectPlan(select.value).subscribe((loaded) => {
        if (!loaded) {
          select.value = this.workspace.selectedPlanId() ?? '';
        }
      });
    }
  }

  protected selectVersion(version: PlanVersionDto): void {
    this.workspace.selectVersion(version.id).subscribe();
  }

  protected selectVersionById(versionId: string, event?: Event): void {
    const select = (event?.target as HTMLSelectElement | undefined) ?? undefined;
    const version = this.workspace.versions().find((item) => item.id === versionId);
    if (version === undefined) {
      if (select !== undefined) {
        select.value = this.workspace.activeVersion()?.id ?? '';
      }
      return;
    }
    this.workspace.selectVersion(version.id).subscribe((loaded) => {
      if (!loaded && select !== undefined) {
        select.value = this.workspace.activeVersion()?.id ?? '';
      }
    });
  }

  protected save(): void {
    this.workspace.save().subscribe();
  }

  protected exportPlan(): void {
    this.workspace.exportCurrent().subscribe({ error: () => undefined });
  }

  protected reload(): void {
    this.workspace.reloadCurrent().subscribe();
  }

  protected publishDemo(): void {
    this.workspace.publishDemo().subscribe();
  }

  protected loadDemo(): void {
    this.workspace.loadLocalDemo().subscribe();
  }

  protected resetPlan(): void {
    if (this.editor.readOnly() || !this.editor.hasChanges()) {
      return;
    }
    this.editor.reset();
  }

  protected clearError(): void {
    this.workspace.clearError();
  }

  protected clearMessage(): void {
    this.workspace.clearMessage();
  }

  protected isHead(version: PlanVersionDto): boolean {
    return this.workspace.headVersion()?.id === version.id;
  }

  protected versionOption(version: PlanVersionDto): string {
    const head = this.isHead(version) ? ' · cabeza' : '';
    return `v${version.versionNo}${head}`;
  }

  protected formatDate(value: string): string {
    return new Intl.DateTimeFormat('es-ES', {
      dateStyle: 'short',
      timeStyle: 'short',
    }).format(new Date(value));
  }
}
