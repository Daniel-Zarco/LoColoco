import { ChangeDetectionStrategy, Component, computed, inject, input, output } from '@angular/core';

import type { PlanVersionDto } from '../../core/api/api.models';
import { DemoSessionService } from '../../core/api/demo-session.service';
import { PlanEditorStore } from '../plan-editor/plan-editor.store';
import { OptimizationStore } from './optimization.store';
import { WorkspaceStore } from './workspace.store';

export type WorkspaceViewMode = '2d' | '3d';

@Component({
  selector: 'app-workspace-bar',
  templateUrl: './workspace-bar.component.html',
  styleUrl: './workspace-bar.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WorkspaceBarComponent {
  protected readonly workspace = inject(WorkspaceStore);
  protected readonly editor = inject(PlanEditorStore);
  protected readonly optimization = inject(OptimizationStore);
  private readonly demoSession = inject(DemoSessionService);

  readonly viewMode = input<WorkspaceViewMode>('2d');
  readonly viewModeChange = output<WorkspaceViewMode>();

  protected readonly connection = computed<{
    tone: 'online' | 'demo' | 'offline';
    label: string;
    detail: string;
  }>(() => {
    if (this.workspace.mode() === 'preview') {
      return this.workspace.connecting()
        ? {
            tone: 'demo',
            label: 'Conectando con el servidor…',
            detail:
              'Vista previa local. Guardado y optimización se habilitarán cuando responda el servidor.',
          }
        : {
            tone: 'offline',
            label: 'Vista previa local',
            detail:
              'Sin conexión con el servidor. Puedes navegar y ver ambas viviendas; guardado y optimización están deshabilitados.',
          };
    }
    if (!this.workspace.apiAvailable()) {
      return {
        tone: 'offline',
        label: 'Sin conexión con la API',
        detail: 'No se puede contactar con la API. El editor sigue funcionando con datos locales.',
      };
    }
    if (this.workspace.mode() === 'demo') {
      return {
        tone: 'demo',
        label: 'Modo demo local',
        detail: 'Estás en modo demo local: los cambios no se guardan hasta publicar el demo.',
      };
    }
    return {
      tone: 'online',
      label: 'Conexión con la API activa',
      detail: 'API conectada: las versiones y los cambios se sincronizan con el servidor.',
    };
  });

  protected readonly history = computed(() => [...this.workspace.versions()].reverse());
  protected readonly canSave = computed(
    () => this.workspace.canSave() && this.editor.hasChanges() && !this.workspace.busy(),
  );
  protected readonly canRestoreDemo = computed(
    () =>
      this.workspace.isDemoSession() && !this.workspace.busy() && !this.optimization.isRunning(),
  );
  protected readonly restoreDemoBlockedReason = computed<string | null>(() => {
    if (!this.workspace.isDemoSession()) {
      return 'Solo disponible en la demo pública.';
    }
    if (this.optimization.isRunning()) {
      return 'Hay una optimización en curso. Espera o cancélala antes de restaurar.';
    }
    if (this.workspace.busy()) {
      return 'Hay un guardado en curso. Espera a que termine.';
    }
    return null;
  });
  protected readonly canRetryConnection = computed(
    () =>
      this.workspace.mode() === 'preview' &&
      !this.workspace.connecting() &&
      !this.workspace.apiAvailable(),
  );
  protected readonly saveState = computed<{ label: string; tone: string }>(() => {
    if (this.workspace.mode() === 'preview') {
      return {
        label: this.workspace.connecting() ? 'Conectando…' : 'Vista previa',
        tone: this.workspace.connecting() ? 'busy' : 'demo',
      };
    }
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

  protected setViewMode(mode: WorkspaceViewMode): void {
    if (mode !== this.viewMode()) {
      this.viewModeChange.emit(mode);
    }
  }

  protected openOptimization(): void {
    if (this.optimization.canStart()) {
      this.optimization.open();
    }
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

  protected restoreOriginalHomes(): void {
    if (!this.canRestoreDemo()) {
      return;
    }
    const confirmed = globalThis.confirm(
      '¿Restaurar las viviendas originales?\n\n' +
        'Se perderá el acceso a los cambios y versiones guardadas de ambas viviendas ' +
        'en esta sesión. Se creará una sesión nueva con las plantillas originales. ' +
        'Esta acción no se puede deshacer.',
    );
    if (!confirmed) {
      return;
    }
    this.demoSession.clear();
    this.demoSession.reload();
  }

  protected retryConnection(): void {
    if (!this.canRetryConnection()) {
      return;
    }
    this.workspace.connect().subscribe();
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
