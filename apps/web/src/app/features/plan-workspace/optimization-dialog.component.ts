import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  HostListener,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import type { ElementRef } from '@angular/core';

import type { AlternativeDto, MoveDto, ScoreComponentDto } from '../../core/api/api.models';
import { Plan3dComponent } from '../plan-3d/plan-3d.component';
import { PlanEditorStore } from '../plan-editor/plan-editor.store';
import type { PlanDocument, Room } from '../plan-editor/plan.models';
import { PlanPreviewComponent } from '../plan-editor/plan-preview.component';
import { OptimizationStore } from './optimization.store';
import { WorkspaceStore } from './workspace.store';

interface ScoreRow {
  label: string;
  component: ScoreComponentDto;
}

@Component({
  selector: 'app-optimization-dialog',
  imports: [Plan3dComponent, PlanPreviewComponent],
  templateUrl: './optimization-dialog.component.html',
  styleUrl: './optimization-dialog.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class OptimizationDialogComponent {
  protected readonly store = inject(OptimizationStore);
  protected readonly workspace = inject(WorkspaceStore);
  protected readonly editor = inject(PlanEditorStore);
  private readonly dialogRoot = viewChild<ElementRef<HTMLElement>>('dialogRoot');

  protected readonly selectedAlternative = this.store.selectedAlternative;
  protected readonly originalPlan = this.editor.originalPlan;
  protected readonly movedFurniture = computed<MoveDto[]>(() =>
    (this.selectedAlternative()?.moves ?? []).filter((move) => move.moveType !== 'stay'),
  );
  protected readonly highlightIds = computed<ReadonlySet<string>>(
    () => new Set(this.movedFurniture().map((move) => move.furnitureId)),
  );
  protected readonly comparisonMode = signal<'2d' | '3d'>('2d');
  protected readonly comparisonScene = signal<'original' | string>('original');
  protected readonly comparisonPlan = computed<PlanDocument | null>(() => {
    const scene = this.comparisonScene();
    if (scene === 'original') {
      return this.originalPlan();
    }
    const alternative =
      this.store.alternatives().find((item) => item.id === scene) ?? this.selectedAlternative();
    return alternative?.proposedSnapshot ?? null;
  });
  protected readonly furnitureLabels = computed(() => {
    const labels = new Map<string, string>();
    for (const item of this.originalPlan()?.furniture ?? []) {
      labels.set(item.id, item.label);
    }
    return labels;
  });
  protected readonly roomNames = computed(() => {
    const names = new Map<string, string>();
    for (const room of this.originalPlan()?.rooms ?? []) {
      names.set(room.id, room.name);
    }
    return names;
  });
  protected readonly scoreRows = computed<ScoreRow[]>(() => {
    const breakdown = this.selectedAlternative()?.scoreBreakdown;
    if (breakdown === undefined) {
      return [];
    }
    return [
      { label: 'Circulación', component: breakdown.circulation },
      { label: 'Espacio libre', component: breakdown.freeSpace },
      { label: 'Funcionalidad', component: breakdown.functionality },
      { label: 'Equilibrio visual', component: breakdown.visualBalance },
    ];
  });
  protected readonly showConfig = computed(() => this.store.phase() === 'idle');
  protected readonly showRunning = computed(
    () =>
      this.store.phase() === 'submitting' ||
      this.store.phase() === 'polling' ||
      this.store.phase() === 'cancelling',
  );
  protected readonly showResults = computed(
    () =>
      this.store.phase() === 'results' ||
      this.store.phase() === 'timeout' ||
      this.store.phase() === 'infeasible' ||
      this.store.phase() === 'failed' ||
      this.store.phase() === 'cancelled',
  );
  protected readonly progress = computed(() => this.store.state()?.progress ?? 0);
  protected readonly statusLabel = computed(() => {
    const state = this.store.state();
    if (state === null) {
      return 'Enviando la petición a la API…';
    }
    switch (state.status) {
      case 'queued':
        return 'En cola: esperando al worker…';
      case 'running':
        return `Resolviendo y validando combinaciones… ${state.progress}%`;
      case 'succeeded':
        return 'Job completado. Cargando alternativas…';
      case 'cancelled':
        return 'Cancelado';
      default:
        return 'Procesando…';
    }
  });
  protected readonly resultSummary = computed(() => {
    const count = this.store.alternatives().length;
    const alternatives = count === 1 ? '1 alternativa' : `${count} alternativas`;
    const state = this.store.state();
    const status = state?.resultStatus;
    const label =
      state?.errorCode === 'TIMEOUT'
        ? 'tiempo agotado'
        : status === 'complete'
          ? 'completado'
          : status === 'partial'
            ? 'parcial'
            : status === 'infeasible'
              ? 'sin propuestas'
              : 'sin resultado';
    return `${alternatives} · ${label}`;
  });
  protected readonly jobSummary = computed(() => {
    const state = this.store.state();
    const label =
      state?.status === 'queued'
        ? 'En cola'
        : state?.status === 'running'
          ? 'En curso'
          : state?.status === 'succeeded'
            ? state.errorCode === 'TIMEOUT'
              ? 'Tiempo agotado'
              : 'Completado'
            : state?.status === 'cancelled'
              ? 'Cancelado'
              : state?.status === 'failed'
                ? 'Fallido'
                : 'Sin estado';
    const mode = state?.mode === 'swap' ? 'intercambio' : 'redistribución';
    return `${label} · ${mode} · ${state?.progress ?? 0}%`;
  });

  constructor() {
    let wasOpen = false;
    effect(() => {
      const isOpen = this.store.isOpen();
      if (isOpen && !wasOpen) {
        this.resetComparison();
        queueMicrotask(() => this.dialogRoot()?.nativeElement.focus());
      }
      wasOpen = isOpen;
    });
  }

  @HostListener('document:keydown', ['$event'])
  protected onKeydown(event: KeyboardEvent): void {
    if (event.key === 'Escape' && this.store.isOpen() && !this.store.isRunning()) {
      event.preventDefault();
      this.resetComparison();
      this.store.close();
    }
  }

  protected open(): void {
    this.resetComparison();
    this.store.open();
  }

  protected close(): void {
    this.resetComparison();
    this.store.close();
  }

  protected start(): void {
    this.resetComparison();
    this.store.start();
  }

  protected cancel(): void {
    this.resetComparison();
    this.store.cancel();
  }

  protected retryPolling(): void {
    this.resetComparison();
    this.store.retryPolling();
  }

  protected startNew(): void {
    this.resetComparison();
    this.store.startNew();
  }

  protected selectAlternative(alternative: AlternativeDto): void {
    this.store.selectAlternative(alternative.id);
    if (this.comparisonMode() === '3d') {
      this.comparisonScene.set(alternative.id);
    }
  }

  protected setComparisonMode(mode: '2d' | '3d'): void {
    this.comparisonMode.set(mode);
    if (mode === '3d') {
      this.comparisonScene.set(this.store.selectedAlternativeId() ?? 'original');
    }
  }

  protected setComparisonScene(scene: 'original' | string): void {
    if (scene !== 'original') {
      this.store.selectAlternative(scene);
    }
    this.comparisonScene.set(scene);
  }

  protected accept(): void {
    this.resetComparison();
    this.store.acceptSelected();
  }

  protected acceptAlternative(alternative: AlternativeDto): void {
    this.resetComparison();
    this.store.acceptAlternative(alternative.id);
  }

  protected warningCount(alternative: AlternativeDto): number {
    return (
      alternative.validation.quality_violations.length +
      alternative.validation.hard_violations.length
    );
  }

  protected isBest(alternative: AlternativeDto): boolean {
    return alternative.rank === 1;
  }

  protected updateAlternatives(event: Event): void {
    this.store.setAlternatives(Number((event.target as HTMLInputElement).value));
  }

  protected updateMode(event: Event): void {
    this.store.setMode((event.target as HTMLSelectElement).value as 'redistribute' | 'swap');
  }

  protected updateMinDiversity(event: Event): void {
    this.store.setMinDiversity(Number((event.target as HTMLInputElement).value));
  }

  protected updateMaxSolve(event: Event): void {
    this.store.setMaxSolveSeconds(Number((event.target as HTMLInputElement).value));
  }

  protected updateMinAisle(event: Event): void {
    this.store.setMinAisle(Number((event.target as HTMLInputElement).value));
  }

  protected updateDoorClearance(event: Event): void {
    this.store.setDoorClearance(Number((event.target as HTMLInputElement).value));
  }

  protected updateSeed(event: Event): void {
    this.store.setSeed(Number((event.target as HTMLInputElement).value));
  }

  protected roomName(room: Room): string {
    return room.name;
  }

  protected movementCount(alternative: AlternativeDto): number {
    return alternative.moves.filter((move) => move.moveType !== 'stay').length;
  }

  protected moveLabel(move: MoveDto): string {
    return this.furnitureLabels().get(move.furnitureId) ?? move.furnitureId;
  }

  protected roomLabel(roomId: string): string {
    return this.roomNames().get(roomId) ?? roomId;
  }

  protected moveVerb(move: MoveDto): string {
    if (move.moveType === 'swap') {
      return 'Cambia de habitación';
    }
    if (move.moveType === 'stay') {
      return 'Se mantiene';
    }
    return 'Cambia de posición';
  }

  protected moveDetail(move: MoveDto): string {
    const rotation =
      move.fromPose.rotationDeg === move.toPose.rotationDeg
        ? ''
        : ` · giro ${move.toPose.rotationDeg}°`;
    return `${this.roomLabel(move.fromRoomId)} → ${this.roomLabel(move.toRoomId)}${rotation}`;
  }

  protected scoreWidth(row: ScoreRow): string {
    return `${Math.max(0, Math.min(100, row.component.raw))}%`;
  }

  private resetComparison(): void {
    this.comparisonMode.set('2d');
    this.comparisonScene.set('original');
  }
}
