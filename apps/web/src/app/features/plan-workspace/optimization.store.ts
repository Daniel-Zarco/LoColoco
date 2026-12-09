import { computed, DestroyRef, inject, Injectable, signal } from '@angular/core';
import type { Subscription } from 'rxjs';
import { catchError, map, type Observable, of, switchMap, throwError, timer } from 'rxjs';

import { ApiError, toApiError } from '../../core/api/api-error';
import type {
  AlternativeDto,
  DiagnosticDto,
  RedistributionMode,
  RedistributionStateDto,
} from '../../core/api/api.models';
import { PlanApiService } from '../../core/api/plan-api.service';
import { PlanEditorStore } from '../plan-editor/plan-editor.store';
import { WorkspaceStore } from './workspace.store';

export type OptimizationPhase =
  | 'idle'
  | 'submitting'
  | 'polling'
  | 'cancelling'
  | 'results'
  | 'timeout'
  | 'infeasible'
  | 'failed'
  | 'cancelled'
  | 'accepted';

export interface OptimizationOptions {
  alternatives: number;
  mode: RedistributionMode;
  minDiversityMm: number;
  maxSolveSeconds: number;
  minAisleMm: number;
  doorClearanceMm: number;
  seed: number;
}

const DEFAULT_OPTIONS: OptimizationOptions = {
  alternatives: 3,
  mode: 'redistribute',
  minDiversityMm: 300,
  maxSolveSeconds: 60,
  minAisleMm: 600,
  doorClearanceMm: 800,
  seed: 42,
};

@Injectable({ providedIn: 'root' })
export class OptimizationStore {
  private readonly api = inject(PlanApiService);
  private readonly workspace = inject(WorkspaceStore);
  private readonly editor = inject(PlanEditorStore);
  private readonly destroyRef = inject(DestroyRef);

  readonly isOpen = signal(false);
  readonly phase = signal<OptimizationPhase>('idle');
  readonly options = signal<OptimizationOptions>({ ...DEFAULT_OPTIONS });
  readonly state = signal<RedistributionStateDto | null>(null);
  readonly redistributionId = signal<string | null>(null);
  readonly alternatives = signal<AlternativeDto[]>([]);
  readonly selectedAlternativeId = signal<string | null>(null);
  readonly error = signal<ApiError | null>(null);
  readonly diagnostics = signal<DiagnosticDto[]>([]);
  readonly message = signal<string | null>(null);

  private pollSubscription: Subscription | null = null;
  private pollAttempt = 0;
  private pollFailures = 0;

  readonly isRunning = computed(() => {
    const phase = this.phase();
    return phase === 'submitting' || phase === 'polling' || phase === 'cancelling';
  });
  readonly canSwap = computed(() => this.editor.selectedRoomIds().length === 2);
  readonly selectedRooms = computed(() => this.editor.selectedRooms());
  readonly lockedFurnitureIds = computed(() =>
    this.editor
      .furniture()
      .filter((item) => item.locked)
      .map((item) => item.id),
  );
  readonly selectedAlternative = computed<AlternativeDto | null>(() => {
    const id = this.selectedAlternativeId();
    return id === null ? null : (this.alternatives().find((item) => item.id === id) ?? null);
  });
  readonly canStart = computed(() => this.blockingReason() === null);
  readonly canRetryPolling = computed(
    () =>
      this.phase() === 'failed' &&
      this.error()?.status === 0 &&
      this.redistributionId() !== null &&
      (this.state() === null ||
        this.state()?.status === 'queued' ||
        this.state()?.status === 'running'),
  );
  readonly blockingReason = computed<string | null>(() => {
    if (this.isRunning()) {
      return 'Hay una generación en curso.';
    }
    if (this.workspace.mode() === 'preview') {
      return 'Espera a que el servidor esté disponible para generar alternativas.';
    }
    if (this.workspace.mode() !== 'api') {
      return 'Publica el demo o carga un plan de la API para generar alternativas.';
    }
    if (this.workspace.isHistorical()) {
      return 'Selecciona la versión cabeza del plano para generar.';
    }
    if (this.workspace.activeVersion() === null) {
      return 'No hay una versión base publicada.';
    }
    if (this.editor.readOnly()) {
      return 'El plano está en solo lectura.';
    }
    const rooms = this.editor.selectedRoomIds().length;
    if (rooms === 0) {
      return 'Selecciona un espacio; para intercambiar, selecciona exactamente dos.';
    }
    if (this.options().mode === 'swap' && rooms !== 2) {
      return 'El modo de intercambio requiere exactamente dos espacios.';
    }
    return null;
  });

  constructor() {
    this.workspace.registerOptimizationLifecycle?.(
      () => this.isRunning(),
      () => this.resetForContextChange(),
    );
    this.destroyRef.onDestroy(() => this.stopPolling());
  }

  resetForContextChange(): void {
    this.stopPolling();
    this.pollAttempt = 0;
    this.pollFailures = 0;
    this.isOpen.set(false);
    this.phase.set('idle');
    this.state.set(null);
    this.redistributionId.set(null);
    this.lastRedistribution.set(null);
    this.alternatives.set([]);
    this.selectedAlternativeId.set(null);
    this.error.set(null);
    this.diagnostics.set([]);
    this.message.set(null);
  }

  open(): void {
    if (this.isRunning()) {
      return;
    }
    this.isOpen.set(true);
    this.error.set(null);
    this.diagnostics.set([]);
    this.alternatives.set([]);
    this.selectedAlternativeId.set(null);
    this.message.set(null);
    this.state.set(null);
    this.redistributionId.set(null);
    this.phase.set('idle');
    const meta = this.workspace.meta();
    this.options.update((options) => ({
      ...options,
      minDiversityMm: meta?.diversity.minDiversityMm ?? options.minDiversityMm,
    }));
  }

  close(): void {
    if (!this.isRunning()) {
      this.isOpen.set(false);
    }
  }

  setAlternatives(value: number): void {
    this.options.update((options) => ({ ...options, alternatives: clamp(value, 1, 3) }));
  }

  setMode(mode: RedistributionMode): void {
    this.options.update((options) => ({ ...options, mode }));
  }

  setMinDiversity(value: number): void {
    this.options.update((options) => ({
      ...options,
      minDiversityMm: Math.max(1, Math.round(value || DEFAULT_OPTIONS.minDiversityMm)),
    }));
  }

  setMaxSolveSeconds(value: number): void {
    this.options.update((options) => ({
      ...options,
      maxSolveSeconds: clamp(Math.round(value || DEFAULT_OPTIONS.maxSolveSeconds), 10, 60),
    }));
  }

  setMinAisle(value: number): void {
    this.options.update((options) => ({
      ...options,
      minAisleMm: Math.max(1, Math.round(value || DEFAULT_OPTIONS.minAisleMm)),
    }));
  }

  setDoorClearance(value: number): void {
    this.options.update((options) => ({
      ...options,
      doorClearanceMm: Math.max(1, Math.round(value || DEFAULT_OPTIONS.doorClearanceMm)),
    }));
  }

  setSeed(value: number): void {
    this.options.update((options) => ({
      ...options,
      seed: Math.max(0, Math.round(value || 0)),
    }));
  }

  start(): void {
    if (!this.canStart()) {
      this.error.set(
        new ApiError(this.blockingReason() ?? 'No se puede iniciar la generación.', {
          code: 'NOT_READY',
          status: 409,
        }),
      );
      return;
    }
    this.error.set(null);
    this.diagnostics.set([]);
    this.alternatives.set([]);
    this.selectedAlternativeId.set(null);
    this.message.set(null);
    this.phase.set('submitting');
    const preparation: Observable<unknown> = this.editor.hasChanges()
      ? this.workspace.save('Guardado automático antes de generar')
      : of(null);
    preparation
      .pipe(
        switchMap(() => this.submit()),
        catchError((error: unknown) => this.handleFailure(error, 'No se pudo generar.')),
      )
      .subscribe();
  }

  retryPolling(): void {
    if (!this.canRetryPolling()) {
      return;
    }
    this.error.set(null);
    this.message.set(null);
    this.phase.set('polling');
    this.pollFailures = 0;
    this.schedulePoll(0, this.state()?.id ?? this.redistributionId() ?? undefined);
  }

  cancel(): void {
    const redistributionId = this.state()?.id ?? this.redistributionId();
    if (redistributionId === null || !this.isRunning()) {
      return;
    }
    this.phase.set('cancelling');
    this.stopPolling();
    this.api
      .cancelRedistribution(redistributionId)
      .pipe(catchError((error: unknown) => this.handleFailure(error, 'No se pudo cancelar.')))
      .subscribe((next) => {
        if (next !== null) {
          this.state.set(next);
          this.phase.set('cancelled');
          this.message.set('Generación cancelada. El job y sus recursos se han detenido.');
          this.diagnostics.set(this.extractDiagnostics(next.errorDetail, next.errorCode));
        }
      });
  }

  selectAlternative(alternativeId: string): void {
    this.selectedAlternativeId.set(alternativeId);
  }

  acceptSelected(): void {
    const alternative = this.selectedAlternative();
    if (alternative !== null) {
      this.acceptAlternative(alternative.id);
    }
  }

  acceptAlternative(alternativeId: string): void {
    const alternative = this.alternatives().find((item) => item.id === alternativeId);
    const planId = this.workspace.selectedPlanId();
    if (alternative === undefined || planId === null) {
      return;
    }
    this.selectAlternative(alternative.id);
    if (!this.workspace.confirmDiscard('aceptar la alternativa')) {
      return;
    }
    this.phase.set('submitting');
    this.error.set(null);
    this.api
      .acceptAlternative(alternative.id)
      .pipe(
        switchMap((accepted) =>
          this.workspace
            .loadPlan(planId, accepted.version.id, false)
            .pipe(map((loaded) => ({ accepted, loaded }))),
        ),
        catchError((error: unknown) =>
          this.handleFailure(error, 'No se pudo aceptar la alternativa.'),
        ),
      )
      .subscribe((result) => {
        if (result === null) {
          return;
        }
        this.phase.set('accepted');
        this.isOpen.set(false);
        this.editor.setNotice(
          'success',
          `Alternativa aceptada como versión v${result.accepted.version.versionNo}.`,
        );
      });
  }

  startNew(): void {
    this.stopPolling();
    this.phase.set('idle');
    this.state.set(null);
    this.redistributionId.set(null);
    this.lastRedistribution.set(null);
    this.alternatives.set([]);
    this.selectedAlternativeId.set(null);
    this.error.set(null);
    this.diagnostics.set([]);
    this.message.set(null);
  }

  private submit(): Observable<void> {
    const version = this.workspace.activeVersion();
    if (version === null) {
      return throwError(() => new ApiError('No hay versión base publicada.', { status: 409 }));
    }
    const options = this.options();
    const payload = {
      planVersionId: version.id,
      mode: options.mode,
      roomIds: this.editor.selectedRoomIds(),
      lockedFurnitureIds: this.lockedFurnitureIds(),
      options: {
        alternatives: options.alternatives,
        profile: 'balanced' as const,
        allowRotationDeg: [0, 90, 180, 270] as const,
        minAisleMm: options.minAisleMm,
        doorClearanceMm: options.doorClearanceMm,
        minDiversityMm: options.minDiversityMm,
        keepItemsInRoom: options.mode === 'redistribute',
        preserveRoomFunction: true,
        maxSolveSeconds: options.maxSolveSeconds,
        seed: options.seed,
      },
    };
    return this.api
      .createRedistribution({
        ...payload,
        options: {
          ...payload.options,
          allowRotationDeg: [...payload.options.allowRotationDeg],
        },
      })
      .pipe(
        map((created) => {
          this.phase.set('polling');
          this.pollAttempt = 0;
          this.pollFailures = 0;
          this.redistributionId.set(created.redistributionId);
          this.schedulePoll(created.pollAfterMs, created.redistributionId);
        }),
      );
  }

  private schedulePoll(delay: number, redistributionId?: string): void {
    this.stopPolling();
    const id =
      redistributionId ??
      this.state()?.id ??
      this.redistributionId() ??
      this.lastRedistributionId();
    if (id === null || id === undefined) {
      return;
    }
    this.pollSubscription = timer(delay)
      .pipe(switchMap(() => this.api.getRedistribution(id)))
      .subscribe({
        next: (next) => this.handleState(next),
        error: (error: unknown) => {
          if (this.pollFailures < 2) {
            this.pollFailures += 1;
            this.schedulePoll(1000 * this.pollFailures);
            return;
          }
          this.handleFailure(error, 'Se perdió la conexión durante el polling.');
        },
      });
  }

  private lastRedistribution = signal<RedistributionStateDto | null>(null);

  private lastRedistributionId(): string | null {
    return this.lastRedistribution()?.id ?? null;
  }

  private handleState(next: RedistributionStateDto): void {
    this.lastRedistribution.set(next);
    this.redistributionId.set(next.id);
    this.state.set(next);
    if (next.status === 'queued' || next.status === 'running') {
      this.pollAttempt += 1;
      this.pollFailures = 0;
      this.schedulePoll(Math.min(1000 * this.pollAttempt, 3000));
      return;
    }
    this.stopPolling();
    if (next.status === 'cancelled') {
      this.phase.set('cancelled');
      this.message.set('La generación fue cancelada.');
      this.diagnostics.set(this.extractDiagnostics(next.errorDetail, next.errorCode));
      return;
    }
    if (next.status === 'failed') {
      this.phase.set('failed');
      this.diagnostics.set(
        this.extractDiagnostics(next.errorDetail ?? next.lastError, next.errorCode),
      );
      this.message.set(messageForError(next.errorCode));
      return;
    }
    this.loadResults(next);
  }

  private loadResults(next: RedistributionStateDto): void {
    if (next.resultStatus === 'infeasible') {
      const timedOut = next.errorCode === 'TIMEOUT';
      this.phase.set(timedOut ? 'timeout' : 'infeasible');
      this.diagnostics.set(this.extractDiagnostics(next.errorDetail, next.errorCode));
      this.message.set(
        timedOut
          ? messageForError('TIMEOUT')
          : 'No existe una distribución válida con las restricciones actuales. Revisa el diagnóstico.',
      );
      return;
    }
    this.api
      .listAlternatives(next.id)
      .pipe(
        catchError((error: unknown) =>
          this.handleFailure(error, 'No se pudieron cargar las alternativas.'),
        ),
      )
      .subscribe((alternatives) => {
        if (alternatives === null) {
          return;
        }
        this.alternatives.set(alternatives);
        if (alternatives.length === 0) {
          this.phase.set('infeasible');
          this.diagnostics.set(this.extractDiagnostics(next.errorDetail, next.errorCode));
          this.message.set('El job terminó sin alternativas válidas.');
          return;
        }
        this.selectedAlternativeId.set(alternatives[0]?.id ?? null);
        this.phase.set('results');
        this.diagnostics.set(this.extractDiagnostics(next.errorDetail, next.errorCode));
        this.message.set(
          next.resultStatus === 'partial'
            ? 'Resultados parciales: se encontraron menos propuestas de las solicitadas.'
            : 'Alternativas listas para comparar y aceptar.',
        );
      });
  }

  private handleFailure(error: unknown, fallback: string): Observable<null> {
    this.stopPolling();
    const apiError = toApiError(error);
    this.error.set(
      apiError.code === 'INTERNAL' && apiError.message === 'Ha ocurrido un error inesperado.'
        ? new ApiError(fallback, { status: apiError.status, code: apiError.code })
        : apiError,
    );
    this.phase.set('failed');
    this.diagnostics.set([]);
    this.message.set(null);
    return of(null);
  }

  private stopPolling(): void {
    this.pollSubscription?.unsubscribe();
    this.pollSubscription = null;
  }

  private extractDiagnostics(
    detail: Record<string, unknown> | null,
    errorCode: string | null,
  ): DiagnosticDto[] {
    const diagnostics: DiagnosticDto[] = [];
    const raw = detail?.['diagnostics'];
    if (Array.isArray(raw)) {
      for (const item of raw) {
        if (typeof item !== 'object' || item === null) {
          continue;
        }
        const record = item as Record<string, unknown>;
        const code = typeof record['code'] === 'string' ? record['code'] : 'DIAGNOSTIC';
        const message =
          typeof record['message'] === 'string'
            ? record['message']
            : 'El solver no pudo completar esta parte.';
        diagnostics.push({
          code,
          message,
          severity: typeof record['severity'] === 'string' ? record['severity'] : undefined,
          suggestion: typeof record['suggestion'] === 'string' ? record['suggestion'] : null,
          furnitureId: typeof record['furnitureId'] === 'string' ? record['furnitureId'] : null,
          roomId: typeof record['roomId'] === 'string' ? record['roomId'] : null,
        });
      }
    }
    if (diagnostics.length === 0 && errorCode !== null) {
      diagnostics.push({
        code: errorCode,
        message: messageForError(errorCode),
      });
    }
    return diagnostics;
  }
}

function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

function messageForError(code: string | null): string {
  switch (code) {
    case 'TIMEOUT':
      return 'La generación agotó el tiempo disponible. Puedes reducir el alcance o aumentar el tiempo.';
    case 'INFEASIBLE':
      return 'No hay una distribución válida para las restricciones seleccionadas.';
    case 'PARTIAL_RESULT':
      return 'Se encontraron resultados parciales antes de agotar el tiempo o la diversidad.';
    case 'CANCELLED':
      return 'La generación fue cancelada.';
    case null:
      return 'La generación terminó sin un resultado utilizable.';
    default:
      return `La generación falló con el código ${code}.`;
  }
}
