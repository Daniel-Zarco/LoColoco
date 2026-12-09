import { inject, Injectable, signal, computed } from '@angular/core';
import {
  catchError,
  defer,
  finalize,
  forkJoin,
  map,
  type Observable,
  of,
  retry,
  switchMap,
  tap,
  throwError,
  timer,
} from 'rxjs';

import { toApiError, ApiError } from '../../core/api/api-error';
import type { MetaDto, PlanDto, PlanVersionDto, ProjectDto } from '../../core/api/api.models';
import { PlanApiService } from '../../core/api/plan-api.service';
import type { PlanDocument } from '../plan-editor/plan.models';
import { PlanEditorStore } from '../plan-editor/plan-editor.store';
import { ReferencePlanService } from '../plan-editor/reference-plan.service';

export type WorkspaceMode = 'api' | 'demo' | 'preview';

const EXAMPLE_PROJECT_NAME = 'Viviendas de ejemplo';
const LEGACY_EXAMPLE_PROJECT_NAME = 'Viviendas de ejemplo LoColoco';
const PREVIEW_PROJECT_ID = 'preview-project';
const PREVIEW_CLASSIC_ID = 'preview-classic';
const PREVIEW_MODERN_ID = 'preview-modern';
const CLASSIC_PLAN_NAME = 'Vivienda clásica';
const LEGACY_CLASSIC_PLAN_NAME = 'Vivienda de referencia residencial';
const MODERN_PLAN_NAME = 'Vivienda moderna';
const LEGACY_MODERN_PLAN_NAME = 'Casa moderna — 3 dormitorios';

function displayProjectName(name: string): string {
  return name === LEGACY_EXAMPLE_PROJECT_NAME ? EXAMPLE_PROJECT_NAME : name;
}

function displayPlanName(name: string): string {
  if (name === LEGACY_CLASSIC_PLAN_NAME) {
    return CLASSIC_PLAN_NAME;
  }
  if (name === LEGACY_MODERN_PLAN_NAME) {
    return MODERN_PLAN_NAME;
  }
  return name;
}

@Injectable({ providedIn: 'root' })
export class WorkspaceStore {
  private readonly api = inject(PlanApiService);
  private readonly reference = inject(ReferencePlanService);
  private readonly editor = inject(PlanEditorStore);
  private optimizationRunning: (() => boolean) | null = null;
  private optimizationReset: (() => void) | null = null;

  readonly mode = signal<WorkspaceMode>('demo');
  readonly projects = signal<ProjectDto[]>([]);
  readonly plans = signal<PlanDto[]>([]);
  readonly versions = signal<PlanVersionDto[]>([]);
  readonly selectedProjectId = signal<string | null>(null);
  readonly selectedPlanId = signal<string | null>(null);
  readonly activeVersion = signal<PlanVersionDto | null>(null);
  readonly meta = signal<MetaDto | null>(null);
  readonly loading = signal(false);
  readonly busy = signal(false);
  readonly apiAvailable = signal(true);
  readonly connecting = signal(false);
  readonly error = signal<ApiError | null>(null);
  readonly message = signal<string | null>(null);

  private readonly previewDocuments = new Map<string, PlanDocument>();
  private previewProject: ProjectDto | null = null;
  private previewPlans: PlanDto[] = [];
  private previewSelectedPlanId = PREVIEW_CLASSIC_ID;

  readonly selectedProject = computed<ProjectDto | null>(() => {
    const id = this.selectedProjectId();
    return id === null ? null : (this.projects().find((project) => project.id === id) ?? null);
  });
  readonly selectedPlan = computed<PlanDto | null>(() => {
    const id = this.selectedPlanId();
    return id === null ? null : (this.plans().find((plan) => plan.id === id) ?? null);
  });
  readonly headVersion = computed<PlanVersionDto | null>(() => this.versions().at(-1) ?? null);
  readonly isHistorical = computed(() => {
    const active = this.activeVersion();
    const head = this.headVersion();
    return active !== null && head !== null && active.id !== head.id;
  });
  readonly canSave = computed(
    () =>
      this.mode() === 'api' &&
      this.activeVersion() !== null &&
      this.selectedPlanId() !== null &&
      !this.isHistorical() &&
      !this.editor.readOnly(),
  );
  readonly canExport = computed(() => this.mode() === 'api' && this.activeVersion() !== null);
  readonly versionLabel = computed(() => {
    if (this.mode() === 'preview') {
      return 'Vista previa';
    }
    const active = this.activeVersion();
    if (active === null) {
      return this.mode() === 'demo' ? 'Demo local' : 'Sin versión';
    }
    return `v${active.versionNo}${this.isHistorical() ? ' · histórica' : ''}`;
  });
  readonly canGenerate = computed(
    () =>
      this.mode() === 'api' &&
      this.activeVersion() !== null &&
      !this.isHistorical() &&
      !this.loading() &&
      !this.busy(),
  );
  // The public demo runs the production build against the seeded example
  // homes. Local development and tests use another environment/project, so
  // the destructive "restore original homes" action stays hidden there.
  readonly isDemoSession = computed(
    () =>
      this.mode() === 'api' &&
      this.meta()?.environment === 'production' &&
      this.selectedProject()?.name === EXAMPLE_PROJECT_NAME,
  );

  bootstrap(): Observable<void> {
    this.loading.set(true);
    this.error.set(null);
    this.message.set(null);
    return this.api.getMeta().pipe(
      tap((meta) => this.meta.set(meta)),
      switchMap(() => this.api.listProjects()),
      switchMap((projects) => this.loadInitialProject(projects, 0)),
      catchError((error: unknown) => {
        const apiError = toApiError(error);
        this.apiAvailable.set(false);
        return this.loadDemo(
          `No se pudo conectar con la API (${apiError.message}). Se muestra el modo demo local.`,
        );
      }),
      finalize(() => this.loading.set(false)),
    );
  }

  loadPreview(): Observable<void> {
    this.error.set(null);
    this.message.set(null);
    return this.reference.loadExamples().pipe(
      tap(({ classic, modern }) => {
        const now = new Date().toISOString();
        const project: ProjectDto = {
          id: PREVIEW_PROJECT_ID,
          name: EXAMPLE_PROJECT_NAME,
          description: 'Vista previa local mientras se conecta el servidor.',
          createdAt: now,
          updatedAt: now,
        };
        this.previewProject = project;
        this.previewDocuments.clear();
        this.previewDocuments.set(PREVIEW_CLASSIC_ID, classic);
        this.previewDocuments.set(PREVIEW_MODERN_ID, modern);
        const toPlan = (id: string, document: PlanDocument): PlanDto => ({
          id,
          projectId: project.id,
          canonicalId: document.id,
          name: displayPlanName(document.name),
          sourceType: 'json',
          sourceRef: null,
          createdAt: now,
        });
        this.previewPlans = [
          toPlan(PREVIEW_CLASSIC_ID, classic),
          toPlan(PREVIEW_MODERN_ID, modern),
        ];
        this.previewSelectedPlanId = PREVIEW_CLASSIC_ID;
        this.applyPreview(PREVIEW_CLASSIC_ID, 'Vista previa local. Conectando con el servidor…');
      }),
      map(() => undefined),
    );
  }

  connect(): Observable<void> {
    if (this.mode() === 'api' || this.connecting()) {
      return of(undefined);
    }
    this.connecting.set(true);
    this.error.set(null);
    this.message.set(null);
    const session$ = defer(() =>
      this.api.getMeta().pipe(
        tap((meta) => this.meta.set(meta)),
        switchMap(() => this.api.listProjects()),
        switchMap((projects) => this.loadInitialProject(projects, 0)),
      ),
    );
    return session$.pipe(
      retry({
        count: 6,
        delay: (_error, retryCount) => timer(Math.min(1000 * 2 ** retryCount, 15000)),
      }),
      tap(() => {
        if (this.mode() !== 'api') {
          throw new ApiError('No se pudo recuperar la sesión de ejemplo.', {
            code: 'NO_SESSION',
            status: 503,
          });
        }
        this.connecting.set(false);
        this.apiAvailable.set(true);
        this.error.set(null);
        this.message.set(null);
      }),
      catchError(() => {
        this.connecting.set(false);
        this.apiAvailable.set(false);
        this.applyPreview(
          this.previewSelectedPlanId,
          'No se pudo conectar con el servidor. Vista previa local: guardado y optimización deshabilitados.',
        );
        this.message.set(
          'No se pudo conectar con el servidor. Sigues viendo una vista previa local.',
        );
        return of(undefined);
      }),
    );
  }

  private applyPreview(planId: string, notice: string): void {
    const project = this.previewProject;
    const selectedPlan = this.previewPlans.find((plan) => plan.id === planId);
    const document =
      selectedPlan === undefined ? undefined : this.previewDocuments.get(selectedPlan.id);
    if (project === null || selectedPlan === undefined || document === undefined) {
      return;
    }
    this.mode.set('preview');
    this.apiAvailable.set(false);
    this.loading.set(false);
    this.busy.set(false);
    this.projects.set([project]);
    this.plans.set(this.previewPlans);
    this.selectedProjectId.set(project.id);
    this.selectedPlanId.set(selectedPlan.id);
    this.previewSelectedPlanId = selectedPlan.id;
    this.activeVersion.set(null);
    this.versions.set([]);
    this.error.set(null);
    this.editor.loadPlan(document, { readOnly: true, notice });
  }

  reloadProjects(): Observable<void> {
    this.busy.set(true);
    return this.api.listProjects().pipe(
      switchMap((projects) => this.loadInitialProject(projects, 0)),
      catchError((error: unknown) =>
        this.fail<void>(error, 'No se pudieron recargar los proyectos.'),
      ),
      finalize(() => this.busy.set(false)),
    );
  }

  selectProject(projectId: string): Observable<boolean> {
    if (projectId === this.selectedProjectId()) {
      return of(true);
    }
    if (this.mode() === 'preview') {
      return of(false);
    }
    this.busy.set(true);
    return this.api.getProject(projectId).pipe(
      switchMap((detail) => {
        const plan = detail.plans.at(-1);
        if (plan === undefined) {
          this.error.set(
            new ApiError('El proyecto no contiene planos. Importa un JSON canónico para empezar.', {
              code: 'EMPTY_PROJECT',
              status: 404,
            }),
          );
          return of(false);
        }
        if (!this.confirmDiscard('cambiar de proyecto')) {
          return of(false);
        }
        this.resetOptimizationContext();
        return this.loadPlan(plan.id, null, false).pipe(
          tap((loaded) => {
            if (!loaded) {
              return;
            }
            const project = this.normalizeProject(detail.project);
            this.projects.set(
              this.projects().some((item) => item.id === project.id)
                ? this.projects()
                : [...this.projects(), project],
            );
            this.selectedProjectId.set(project.id);
            this.plans.set(detail.plans.map((item) => this.normalizePlan(item)));
          }),
        );
      }),
      catchError((error: unknown) => this.fail<boolean>(error, 'No se pudo abrir el proyecto.')),
      finalize(() => this.busy.set(false)),
    );
  }

  selectPlan(planId: string): Observable<boolean> {
    if (planId === this.selectedPlanId()) {
      return of(true);
    }
    if (this.mode() === 'preview') {
      const document = this.previewDocuments.get(planId);
      const plan = this.previewPlans.find((item) => item.id === planId);
      if (document === undefined || plan === undefined) {
        return of(false);
      }
      this.selectedPlanId.set(plan.id);
      this.previewSelectedPlanId = plan.id;
      this.activeVersion.set(null);
      this.versions.set([]);
      this.editor.loadPlan(document, {
        readOnly: true,
        notice: `Vista previa local: ${plan.name}.`,
      });
      this.message.set(null);
      return of(true);
    }
    if (!this.confirmDiscard('cambiar de plano')) {
      return of(false);
    }
    this.resetOptimizationContext();
    return this.loadPlan(planId, null, false);
  }

  loadPlan(planId: string, versionId: string | null, guard = true): Observable<boolean> {
    if (guard && !this.confirmDiscard('cargar otra versión')) {
      return of(false);
    }
    this.busy.set(true);
    this.error.set(null);
    this.message.set(null);
    return forkJoin({
      detail: this.api.getPlan(planId),
      versions: this.api.listVersions(planId),
    }).pipe(
      switchMap(({ detail, versions }) => {
        const head = detail.headVersion ?? versions.at(-1) ?? null;
        if (head === null) {
          return throwError(
            () =>
              new ApiError('El plano no tiene versiones disponibles.', {
                code: 'EMPTY_PLAN',
                status: 404,
              }),
          );
        }
        const targetId = versionId ?? head.id;
        return this.api
          .getVersion(targetId)
          .pipe(map((document) => ({ detail, versions, targetId, document })));
      }),
      tap(({ detail, versions, targetId, document }) => {
        this.selectedProjectId.set(detail.plan.projectId);
        this.selectedPlanId.set(detail.plan.id);
        if (!this.plans().some((plan) => plan.id === detail.plan.id)) {
          this.plans.set([this.normalizePlan(detail.plan)]);
        }
        this.versions.set(versions);
        this.applyDocument(targetId, document);
      }),
      map(() => true),
      catchError((error: unknown) => this.fail<boolean>(error, 'No se pudo cargar el plano.')),
      finalize(() => this.busy.set(false)),
    );
  }

  selectVersion(versionId: string): Observable<boolean> {
    const planId = this.selectedPlanId();
    if (planId === null || versionId === this.activeVersion()?.id) {
      return of(versionId === this.activeVersion()?.id);
    }
    if (!this.confirmDiscard('cambiar de versión')) {
      return of(false);
    }
    this.resetOptimizationContext();
    this.busy.set(true);
    this.error.set(null);
    this.message.set(null);
    return this.api.getVersion(versionId).pipe(
      tap((document) => this.applyDocument(versionId, document)),
      map(() => true),
      catchError((error: unknown) => this.fail<boolean>(error, 'No se pudo abrir la versión.')),
      finalize(() => this.busy.set(false)),
    );
  }

  returnToHead(): Observable<boolean> {
    const head = this.headVersion();
    return head === null ? of(false) : this.selectVersion(head.id);
  }

  reloadCurrent(): Observable<boolean> {
    const planId = this.selectedPlanId();
    if (planId === null) {
      return of(false);
    }
    if (!this.confirmDiscard('recargar el plano')) {
      return of(false);
    }
    this.resetOptimizationContext();
    return this.loadPlan(planId, null, false);
  }

  save(note = 'Guardado desde el editor'): Observable<PlanVersionDto> {
    const planId = this.selectedPlanId();
    const base = this.activeVersion();
    const plan = this.editor.plan();
    if (
      this.mode() !== 'api' ||
      planId === null ||
      base === null ||
      plan === null ||
      this.isHistorical()
    ) {
      return throwError(
        () =>
          new ApiError(
            'No se puede guardar: el plano no está en modo API o la versión no es la cabeza.',
            { code: 'NOT_WRITABLE', status: 409 },
          ),
      );
    }
    this.busy.set(true);
    this.error.set(null);
    return this.api.saveVersion(planId, base.id, plan, note).pipe(
      switchMap((saved) =>
        this.api.listVersions(planId).pipe(map((versions) => ({ saved, versions }))),
      ),
      tap(({ saved, versions }) => {
        this.versions.set(versions);
        this.activeVersion.set(saved.version);
        this.editor.acceptServerPlan(
          plan,
          saved.created
            ? `Versión v${saved.version.versionNo} guardada en PostgreSQL.`
            : 'No había cambios de contenido; se mantiene la versión actual.',
        );
        this.message.set(
          saved.created
            ? `Versión v${saved.version.versionNo} creada. La versión anterior permanece inmutable.`
            : 'El servidor confirmó que el contenido coincide con la versión actual.',
        );
      }),
      map(({ saved }) => saved.version),
      catchError((error: unknown) =>
        this.fail<PlanVersionDto>(error, 'No se pudo guardar la versión.'),
      ),
      finalize(() => this.busy.set(false)),
    );
  }

  exportCurrent(): Observable<boolean> {
    const version = this.activeVersion();
    const plan = this.editor.plan();
    if (this.mode() !== 'api' || version === null) {
      return throwError(
        () => new ApiError('Exportar requiere una versión publicada en la API.', { status: 409 }),
      );
    }
    this.busy.set(true);
    return this.api.exportVersion(version.id).pipe(
      tap((blob) => {
        const filename = `locoloco-${slug(plan?.name ?? 'plano')}-v${version.versionNo}.json`;
        downloadBlob(blob, filename);
        this.message.set(`Exportado ${filename}.`);
      }),
      map(() => true),
      catchError((error: unknown) => this.fail<boolean>(error, 'No se pudo exportar el plano.')),
      finalize(() => this.busy.set(false)),
    );
  }

  publishDemo(): Observable<boolean> {
    const plan = this.editor.plan();
    if (plan === null) {
      return of(false);
    }
    if (!this.apiAvailable()) {
      this.error.set(
        new ApiError('La API no está disponible. No se puede publicar el modo demo.', {
          status: 503,
        }),
      );
      return of(false);
    }
    this.busy.set(true);
    this.error.set(null);
    const name = `LoColoco demo ${new Date().toISOString().slice(0, 10)}`;
    return this.api.createProject(name, 'Importado desde el modo demo local').pipe(
      switchMap((project) =>
        this.api.importPlan(project.id, plan).pipe(map((imported) => ({ project, imported }))),
      ),
      switchMap(({ project, imported }) =>
        this.loadPlan(imported.plan.id, imported.version.id, false).pipe(
          tap((loaded) => {
            if (!loaded) {
              return;
            }
            this.projects.update((projects) => [...projects, project]);
            this.plans.set([this.normalizePlan(imported.plan)]);
            this.selectedProjectId.set(project.id);
            this.selectedPlanId.set(imported.plan.id);
            this.message.set('Demo publicada en la API. Ya puedes guardar y generar alternativas.');
          }),
        ),
      ),
      catchError((error: unknown) =>
        this.fail<boolean>(error, 'No se pudo publicar el demo en la API.'),
      ),
      finalize(() => this.busy.set(false)),
    );
  }

  loadLocalDemo(): Observable<boolean> {
    if (!this.confirmDiscard('abrir el modo demo local')) {
      return of(false);
    }
    this.resetOptimizationContext();
    this.loading.set(true);
    this.error.set(null);
    return this.loadDemo('Modo demo local: cambios no persistidos.').pipe(
      map(() => true),
      catchError((error: unknown) => this.fail<boolean>(error, 'No se pudo abrir el demo local.')),
      finalize(() => this.loading.set(false)),
    );
  }

  registerOptimizationLifecycle(running: () => boolean, reset: () => void): void {
    this.optimizationRunning = running;
    this.optimizationReset = reset;
  }

  confirmDiscard(action: string): boolean {
    if (this.optimizationRunning?.() === true) {
      this.message.set(
        'Hay una generación en curso. Cancélala o espera a que termine antes de cambiar de contexto.',
      );
      return false;
    }
    if (!this.editor.hasChanges()) {
      return true;
    }
    return globalThis.confirm(
      `Hay cambios sin guardar en el plano. Si continúas para ${action}, se descartarán.`,
    );
  }

  private resetOptimizationContext(): void {
    this.optimizationReset?.();
  }

  clearError(): void {
    this.error.set(null);
  }

  clearMessage(): void {
    this.message.set(null);
  }

  private loadInitialProject(projects: ProjectDto[], index: number): Observable<void> {
    const visible = this.visibleProjects(projects);
    this.projects.set(visible);
    if (visible.length === 0) {
      return this.loadDemo('No hay proyectos disponibles. Se muestra el demo local.');
    }
    const ordered = this.orderedInitialProjects(visible);
    const project = ordered[index];
    if (project === undefined) {
      return this.loadDemo('No hay proyectos con planos. Se muestra el demo local.');
    }
    const preferredPlanName = this.mode() === 'preview' ? this.selectedPlan()?.name : null;
    return this.api.getProject(project.id).pipe(
      switchMap((detail) => {
        const plan =
          (preferredPlanName === null
            ? undefined
            : detail.plans.find((item) => item.name === preferredPlanName)) ?? detail.plans.at(-1);
        if (plan === undefined) {
          return this.loadInitialProject(projects, index + 1);
        }
        this.mode.set('api');
        this.selectedProjectId.set(detail.project.id);
        this.plans.set(detail.plans.map((item) => this.normalizePlan(item)));
        this.selectedPlanId.set(plan.id);
        return this.loadPlan(plan.id, null, false).pipe(map(() => undefined));
      }),
      catchError(() => this.loadInitialProject(projects, index + 1)),
    );
  }

  private visibleProjects(projects: ProjectDto[]): ProjectDto[] {
    return projects
      .filter((project) => project.isTest !== true)
      .map((project) => this.normalizeProject(project));
  }

  private orderedInitialProjects(projects: ProjectDto[]): ProjectDto[] {
    const selectedId = this.selectedProjectId();
    const preferred =
      (selectedId === null ? undefined : projects.find((project) => project.id === selectedId)) ??
      projects.find((project) => project.name === EXAMPLE_PROJECT_NAME);
    if (preferred === undefined) {
      return [...projects].reverse();
    }
    return [preferred, ...projects.filter((project) => project.id !== preferred.id)];
  }

  private normalizeProject(project: ProjectDto): ProjectDto {
    return { ...project, name: displayProjectName(project.name) };
  }

  private normalizePlan(plan: PlanDto): PlanDto {
    return { ...plan, name: displayPlanName(plan.name) };
  }

  private loadDemo(reason: string): Observable<void> {
    return this.reference.load().pipe(
      tap((plan) => {
        this.mode.set('demo');
        this.error.set(null);
        this.projects.set([]);
        this.plans.set([]);
        this.versions.set([]);
        this.selectedProjectId.set(null);
        this.selectedPlanId.set(null);
        this.activeVersion.set(null);
        this.editor.loadPlan(plan, { notice: reason });
        this.message.set(reason);
      }),
      map(() => undefined),
    );
  }

  private applyDocument(versionId: string, document: PlanDocument): void {
    const version = this.versions().find((item) => item.id === versionId) ?? this.activeVersion();
    if (version === null) {
      throw new ApiError('La versión cargada no está en el historial del plano.', {
        code: 'VERSION_NOT_FOUND',
        status: 404,
      });
    }
    const head = this.headVersion();
    const historical = head !== null && head.id !== version.id;
    this.mode.set('api');
    this.activeVersion.set(version);
    this.error.set(null);
    this.editor.loadPlan(document, {
      readOnly: historical,
      notice: historical
        ? `Versión v${version.versionNo} en solo lectura. Vuelve a la cabeza para editar.`
        : `Versión v${version.versionNo} cargada desde la API.`,
    });
    this.message.set(null);
  }

  private fail<T>(error: unknown, fallback: string): Observable<T> {
    const apiError = toApiError(error);
    this.error.set(
      apiError.message === 'Ha ocurrido un error inesperado.'
        ? new ApiError(fallback, { status: apiError.status, code: apiError.code })
        : apiError,
    );
    return throwError(() => apiError);
  }
}

function slug(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 48);
}

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}
