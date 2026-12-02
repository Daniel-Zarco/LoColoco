import { HttpErrorResponse } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { of, Subject, throwError } from 'rxjs';

import type {
  AlternativeDto,
  MetaDto,
  PlanVersionDto,
  RedistributionStateDto,
} from '../../core/api/api.models';
import { PlanApiService } from '../../core/api/plan-api.service';
import { PlanEditorStore } from '../plan-editor/plan-editor.store';
import { makeTestPlan } from '../plan-editor/plan.test-fixture';
import { OptimizationStore } from './optimization.store';
import { WorkspaceStore } from './workspace.store';

const meta: MetaDto = {
  schemaVersion: '0.1.0',
  catalogVersion: '2026.10',
  catalogItems: 26,
  limits: { maxRoomsPerPlan: 10, maxFurniturePerPlan: 50 },
  scoring: { circulation: 0.35, freeSpace: 0.3, functionality: 0.25, visualBalance: 0.1 },
  diversity: { minDiversityMm: 300 },
  environment: 'test',
  apiVersion: '0.1.0',
};

const version: PlanVersionDto = {
  id: 'version_1',
  planId: 'plan_1',
  versionNo: 1,
  parentVersionId: null,
  schemaVersion: '0.1.0',
  catalogVersion: '2026.10',
  contentHash: 'a'.repeat(64),
  createdAt: '2026-10-27T10:00:00Z',
  createdBy: 'local',
  note: null,
};

const snapshot = makeTestPlan();
snapshot.furniture = snapshot.furniture.map((item) =>
  item.id === 'f_sofa' ? { ...item, pose: { ...item.pose, centerMm: [2400, 700] } } : item,
);

const alternative: AlternativeDto = {
  id: 'alternative_1',
  redistributionId: 'redistribution_1',
  rank: 1,
  score: 88.4,
  scoreBreakdown: {
    circulation: { raw: 90, weight: 0.35, weighted: 31.5 },
    freeSpace: { raw: 86, weight: 0.3, weighted: 25.8 },
    functionality: { raw: 88, weight: 0.25, weighted: 22 },
    visualBalance: { raw: 91, weight: 0.1, weighted: 9.1 },
  },
  status: 'proposed',
  moves: [
    {
      furnitureId: 'f_sofa',
      moveType: 'move',
      fromRoomId: 'room_living',
      toRoomId: 'room_living',
      fromPose: { centerMm: [1200, 500], widthMm: 1800, depthMm: 800, rotationDeg: 0 },
      toPose: { centerMm: [2400, 700], widthMm: 1800, depthMm: 800, rotationDeg: 0 },
      locked: false,
    },
  ],
  validation: {
    valid: true,
    hard_violations: [],
    quality_violations: [],
    rooms: {},
    checked_rules: [],
    config: {},
  },
  proposedSnapshot: snapshot,
  solverStats: {},
  createdAt: '2026-10-27T10:01:00Z',
};

function state(overrides: Partial<RedistributionStateDto> = {}): RedistributionStateDto {
  return {
    id: 'redistribution_1',
    jobId: 'job_1',
    planVersionId: version.id,
    mode: 'redistribute',
    roomIds: ['room_living'],
    lockedFurnitureIds: [],
    options: {
      alternatives: 3,
      profile: 'balanced',
      allowRotationDeg: [0, 90, 180, 270],
      minAisleMm: 600,
      doorClearanceMm: 800,
      minDiversityMm: 300,
      keepItemsInRoom: true,
      preserveRoomFunction: true,
      maxSolveSeconds: 90,
      seed: 42,
    },
    status: 'succeeded',
    progress: 100,
    attempts: 1,
    resultStatus: 'complete',
    errorCode: null,
    errorDetail: null,
    lastError: null,
    createdAt: '2026-10-27T10:00:00Z',
    startedAt: '2026-10-27T10:00:01Z',
    finishedAt: '2026-10-27T10:00:03Z',
    updatedAt: '2026-10-27T10:00:03Z',
    ...overrides,
  };
}

function makeApi() {
  return {
    getMeta: vi.fn(() => of(meta)),
    listProjects: vi.fn(),
    getProject: vi.fn(),
    createProject: vi.fn(),
    importPlan: vi.fn(),
    getPlan: vi.fn(),
    listVersions: vi.fn(),
    getVersion: vi.fn(),
    saveVersion: vi.fn(),
    exportVersion: vi.fn(),
    createRedistribution: vi.fn(() =>
      of({
        jobId: 'job_1',
        redistributionId: 'redistribution_1',
        status: 'queued' as const,
        pollAfterMs: 1,
      }),
    ),
    getRedistribution: vi.fn(() => of(state())),
    cancelRedistribution: vi.fn(() =>
      of(state({ status: 'cancelled', resultStatus: null, errorCode: 'CANCELLED' })),
    ),
    listAlternatives: vi.fn(() => of([alternative])),
    acceptAlternative: vi.fn(() =>
      of({
        alternativeId: alternative.id,
        version: { ...version, id: 'version_2', versionNo: 2 },
        created: true,
      }),
    ),
  };
}

function setup(api: ReturnType<typeof makeApi>) {
  const mode = signalValue<'api' | 'demo'>('api');
  const isHistorical = signalValue(false);
  const selectedPlanId = signalValue<string | null>('plan_1');
  const activeVersion = signalValue<PlanVersionDto | null>(version);
  const workspaceFake = {
    mode,
    isHistorical,
    selectedPlanId,
    activeVersion,
    meta: signalValue<MetaDto | null>(meta),
    save: vi.fn(() => of(version)),
    confirmDiscard: vi.fn(() => true),
    loadPlan: vi.fn(() => of(true)),
  };
  TestBed.configureTestingModule({
    providers: [
      PlanEditorStore,
      OptimizationStore,
      { provide: PlanApiService, useValue: api },
      { provide: WorkspaceStore, useValue: workspaceFake },
    ],
  });
  const editor = TestBed.inject(PlanEditorStore);
  editor.loadPlan(makeTestPlan());
  editor.selectRoom('room_living');
  return {
    store: TestBed.inject(OptimizationStore),
    editor,
    workspace: workspaceFake,
  };
}

function signalValue<T>(value: T): { (): T; set: (next: T) => void } {
  let current = value;
  return Object.assign(() => current, { set: (next: T) => (current = next) });
}

describe('OptimizationStore', () => {
  it('creates a job, polls it and exposes ranked alternatives', async () => {
    const api = makeApi();
    const { store } = setup(api);
    store.open();

    store.start();

    await vi.waitFor(() => expect(store.phase()).toBe('results'));
    expect(api.createRedistribution).toHaveBeenCalledOnce();
    expect(api.getRedistribution).toHaveBeenCalled();
    expect(api.listAlternatives).toHaveBeenCalledWith('redistribution_1');
    expect(store.alternatives()).toHaveLength(1);
    expect(store.selectedAlternative()?.id).toBe(alternative.id);
    expect(store.state()?.resultStatus).toBe('complete');
  });

  it('maps partial results and keeps their diagnostic context', async () => {
    const api = makeApi();
    api.getRedistribution.mockReturnValue(
      of(
        state({
          resultStatus: 'partial',
          errorCode: 'PARTIAL_RESULT',
          errorDetail: { reason: 'NO_DIVERSE_SOLUTIONS', diagnostics: [] },
        }),
      ),
    );
    const { store } = setup(api);
    store.open();
    store.start();

    await vi.waitFor(() => expect(store.phase()).toBe('results'));
    expect(store.message()).toContain('Resultados parciales');
    expect(store.alternatives()).toHaveLength(1);
  });

  it('reports infeasibility diagnostics without requesting alternatives', async () => {
    const api = makeApi();
    api.getRedistribution.mockReturnValue(
      of(
        state({
          resultStatus: 'infeasible',
          errorCode: 'INFEASIBLE',
          errorDetail: {
            reason: 'NO_CANDIDATES',
            diagnostics: [
              {
                code: 'ITEM_NO_CANDIDATES',
                message: 'Sin posiciones válidas para el armario.',
                suggestion: 'Desbloquea la cama o reduce el armario.',
              },
            ],
          },
        }),
      ),
    );
    const { store } = setup(api);
    store.open();
    store.start();

    await vi.waitFor(() => expect(store.phase()).toBe('infeasible'));
    expect(api.listAlternatives).not.toHaveBeenCalled();
    expect(store.diagnostics()[0]?.code).toBe('ITEM_NO_CANDIDATES');
    expect(store.diagnostics()[0]?.suggestion).toContain('Desbloquea');
  });

  it('cancels an in-flight generation', async () => {
    const api = makeApi();
    const pending = new Subject<RedistributionStateDto>();
    api.getRedistribution.mockReturnValue(pending.asObservable());
    const { store } = setup(api);
    store.open();
    store.start();

    expect(store.isRunning()).toBe(true);
    store.cancel();

    await vi.waitFor(() => expect(store.phase()).toBe('cancelled'));
    expect(api.cancelRedistribution).toHaveBeenCalledWith('redistribution_1');
    expect(store.state()?.status).toBe('cancelled');
  });

  it('accepts the selected alternative and loads the created version', async () => {
    const api = makeApi();
    const { store, workspace } = setup(api);
    store.open();
    store.start();
    await vi.waitFor(() => expect(store.phase()).toBe('results'));

    store.acceptSelected();

    await vi.waitFor(() => expect(store.phase()).toBe('accepted'));
    expect(api.acceptAlternative).toHaveBeenCalledWith(alternative.id);
    expect(workspace.loadPlan).toHaveBeenCalledWith('plan_1', 'version_2', false);
    expect(store.isOpen()).toBe(false);
  });

  it('sends a swap job only with two rooms and keepItemsInRoom disabled', () => {
    const api = makeApi();
    const { store, editor } = setup(api);
    editor.selectRoom('room_bed');
    store.open();
    store.setMode('swap');

    store.start();

    expect(api.createRedistribution).toHaveBeenCalledWith(
      expect.objectContaining({
        mode: 'swap',
        roomIds: ['room_living', 'room_bed'],
        options: expect.objectContaining({ keepItemsInRoom: false }),
      }),
    );
    store.startNew();
  });

  it('keeps results retryable when acceptance conflicts', async () => {
    const api = makeApi();
    api.acceptAlternative.mockReturnValue(
      throwError(
        () =>
          new HttpErrorResponse({
            status: 409,
            error: { code: 'CONFLICT', detail: 'La versión base ya no es la cabeza.' },
          }),
      ),
    );
    const { store } = setup(api);
    store.open();
    store.start();
    await vi.waitFor(() => expect(store.phase()).toBe('results'));

    store.acceptSelected();

    await vi.waitFor(() => expect(store.phase()).toBe('failed'));
    expect(store.error()?.status).toBe(409);
    expect(store.alternatives()).toHaveLength(1);
    expect(store.selectedAlternative()?.id).toBe(alternative.id);
    expect(store.isOpen()).toBe(true);

    store.startNew();
    expect(store.phase()).toBe('idle');
  });

  it('does not accept when the discard guard is rejected', async () => {
    const api = makeApi();
    const { store, workspace } = setup(api);
    store.open();
    store.start();
    await vi.waitFor(() => expect(store.phase()).toBe('results'));
    workspace.confirmDiscard.mockReturnValue(false);

    store.acceptSelected();

    expect(api.acceptAlternative).not.toHaveBeenCalled();
    expect(store.phase()).toBe('results');
    expect(store.error()).toBeNull();
  });

  it('shows timeout diagnostics and recovers through a new generation', async () => {
    const api = makeApi();
    api.getRedistribution.mockReturnValue(
      of(
        state({
          status: 'failed',
          resultStatus: null,
          errorCode: 'TIMEOUT',
          errorDetail: { message: 'hard timeout' },
        }),
      ),
    );
    const { store } = setup(api);
    store.open();
    store.start();

    await vi.waitFor(() => expect(store.phase()).toBe('failed'));
    expect(store.message()).toContain('tiempo');
    expect(store.diagnostics()[0]?.code).toBe('TIMEOUT');

    store.startNew();
    expect(store.phase()).toBe('idle');
    expect(store.error()).toBeNull();
  });

  it('distinguishes a solver timeout from an infeasible result', async () => {
    const api = makeApi();
    api.getRedistribution.mockReturnValue(
      of(
        state({
          status: 'succeeded',
          resultStatus: 'infeasible',
          errorCode: 'TIMEOUT',
          errorDetail: { diagnostics: [] },
        }),
      ),
    );
    const { store } = setup(api);
    store.open();
    store.start();

    await vi.waitFor(() => expect(store.phase()).toBe('timeout'));
    expect(store.message()).toContain('tiempo');
    expect(store.state()?.errorCode).toBe('TIMEOUT');

    api.getRedistribution.mockReturnValue(
      of(
        state({
          status: 'succeeded',
          resultStatus: 'infeasible',
          errorCode: 'INFEASIBLE',
          errorDetail: { diagnostics: [] },
        }),
      ),
    );
    store.startNew();
    store.open();
    store.start();

    await vi.waitFor(() => expect(store.phase()).toBe('infeasible'));
    expect(store.message()).toContain('No existe');
  });

  it('retries polling and then reports a recoverable connection loss', async () => {
    const api = makeApi();
    api.getRedistribution.mockReturnValue(
      throwError(() => new HttpErrorResponse({ status: 0, error: new ProgressEvent('error') })),
    );
    const { store } = setup(api);
    store.open();
    store.start();

    await vi.waitFor(() => expect(store.phase()).toBe('failed'), { timeout: 8000 });
    expect(api.getRedistribution).toHaveBeenCalledTimes(3);
    expect(store.error()?.status).toBe(0);
    expect(store.message()).toBeNull();
    expect(store.canRetryPolling()).toBe(true);

    api.getRedistribution.mockReturnValue(of(state()));
    store.retryPolling();

    await vi.waitFor(() => expect(store.phase()).toBe('results'));
    expect(store.alternatives()).toHaveLength(1);
    expect(store.canRetryPolling()).toBe(false);
  });

  it('requires two rooms for swap before starting', () => {
    const api = makeApi();
    const { store } = setup(api);
    store.open();
    store.setMode('swap');

    expect(store.canStart()).toBe(false);
    expect(store.blockingReason()).toContain('intercambio');
    store.start();
    expect(api.createRedistribution).not.toHaveBeenCalled();
  });
});
