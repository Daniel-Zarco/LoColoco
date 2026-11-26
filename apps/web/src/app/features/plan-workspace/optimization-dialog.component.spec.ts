import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';

import { ApiError } from '../../core/api/api-error';
import type {
  AlternativeDto,
  MetaDto,
  PlanVersionDto,
  RedistributionStateDto,
} from '../../core/api/api.models';
import { PlanApiService } from '../../core/api/plan-api.service';
import { PlanEditorStore } from '../plan-editor/plan-editor.store';
import { makeTestPlan } from '../plan-editor/plan.test-fixture';
import { OptimizationDialogComponent } from './optimization-dialog.component';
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
  id: 'v1',
  planId: 'plan1',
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
  item.id === 'f_sofa' ? { ...item, pose: { ...item.pose, centerMm: [2300, 700] } } : item,
);

const alternative: AlternativeDto = {
  id: 'alt1',
  redistributionId: 'r1',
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
      toPose: { centerMm: [2300, 700], widthMm: 1800, depthMm: 800, rotationDeg: 0 },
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

const state: RedistributionStateDto = {
  id: 'r1',
  jobId: 'job1',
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
};

function signalValue<T>(value: T): { (): T; set: (next: T) => void } {
  let current = value;
  return Object.assign(() => current, { set: (next: T) => (current = next) });
}

async function setup() {
  const workspace = {
    mode: signalValue<'api' | 'demo'>('api'),
    isHistorical: signalValue(false),
    selectedPlanId: signalValue<string | null>('plan1'),
    activeVersion: signalValue<PlanVersionDto | null>(version),
    meta: signalValue<MetaDto | null>(meta),
    save: vi.fn(() => of(version)),
    confirmDiscard: vi.fn(() => true),
    loadPlan: vi.fn(() => of(true)),
  };
  const api = {
    createRedistribution: vi.fn(),
    getRedistribution: vi.fn(),
    cancelRedistribution: vi.fn(),
    listAlternatives: vi.fn(),
    acceptAlternative: vi.fn(),
  };
  TestBed.configureTestingModule({
    imports: [OptimizationDialogComponent],
    providers: [
      PlanEditorStore,
      OptimizationStore,
      { provide: PlanApiService, useValue: api },
      { provide: WorkspaceStore, useValue: workspace },
    ],
  });
  await TestBed.compileComponents();
  const editor = TestBed.inject(PlanEditorStore);
  editor.loadPlan(makeTestPlan());
  editor.selectRoom('room_living');
  return {
    fixture: TestBed.createComponent(OptimizationDialogComponent),
    store: TestBed.inject(OptimizationStore),
    editor,
  };
}

describe('OptimizationDialogComponent', () => {
  it('renders the accessible configuration dialog', async () => {
    const { fixture, store } = await setup();
    store.open();
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    const dialog = root.querySelector('[role="dialog"]');
    expect(dialog?.getAttribute('aria-modal')).toBe('true');
    expect(root.textContent).toContain('Generar alternativas');
    expect(root.textContent).toContain('Redistribuir');
    expect(root.textContent).toContain('1 de 2 espacios');
    expect(root.textContent).toContain('Generar con worker');
  });

  it('renders scores, visual comparison and movement diff for a result', async () => {
    const { fixture, store } = await setup();
    store.open();
    store.phase.set('results');
    store.state.set(state);
    store.alternatives.set([alternative]);
    store.selectedAlternativeId.set(alternative.id);
    store.message.set('Alternativas listas para comparar y aceptar.');
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    expect(root.querySelectorAll('.alternative-card')).toHaveLength(1);
    expect(root.querySelector('.score')?.textContent).toContain('88.4');
    expect(root.querySelectorAll('.alternative-card app-plan-preview')).toHaveLength(1);
    expect(root.querySelectorAll('.comparison-grid app-plan-preview')).toHaveLength(2);
    expect(root.textContent).toContain('Sofá');
    expect(root.textContent).toContain('Cambia de posición');
    expect(root.textContent).toContain('Aceptar como nueva versión');
  });

  it('starts the visual comparison in 2D and exposes read-only 3D proposal tabs', async () => {
    const { fixture, store } = await setup();
    store.open();
    store.phase.set('results');
    store.state.set(state);
    store.alternatives.set([alternative]);
    store.selectedAlternativeId.set(alternative.id);
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    expect(root.querySelector('.comparison-grid')).not.toBeNull();
    expect(root.querySelector('.comparison-tabs')).toBeNull();

    const buttons = [...root.querySelectorAll<HTMLButtonElement>('.comparison-mode button')];
    buttons.find((button) => button.textContent?.trim() === '3D')?.click();
    fixture.detectChanges();

    expect(root.querySelector('.comparison-grid')).toBeNull();
    const tabs = root.querySelector('.comparison-tabs');
    expect(tabs).not.toBeNull();
    expect(tabs?.textContent).toContain('Original');
    expect(tabs?.textContent).toContain('#1');
    expect(tabs?.querySelector('button.active')?.textContent).toContain('#1');
    expect(root.querySelector('.comparison-3d')).not.toBeNull();

    buttons.find((button) => button.textContent?.trim() === '2D')?.click();
    fixture.detectChanges();
    expect(root.querySelector('.comparison-grid')).not.toBeNull();
    expect(root.querySelector('.comparison-tabs')).toBeNull();
  });

  it('updates generation controls and closes the dialog', async () => {
    const { fixture, store, editor } = await setup();
    editor.selectRoom('room_bed');
    store.open();
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;

    const numbers = root.querySelectorAll<HTMLInputElement>('input[type="number"]');
    const values = ['2', '450', '45', '550', '900', '7'];
    numbers.forEach((input, index) => {
      input.value = values[index] ?? input.value;
      input.dispatchEvent(new Event('change'));
    });
    const swap = root.querySelector<HTMLInputElement>('input[value="swap"]');
    swap?.click();
    fixture.detectChanges();

    expect(store.options().alternatives).toBe(2);
    expect(store.options().minDiversityMm).toBe(450);
    expect(store.options().maxSolveSeconds).toBe(45);
    expect(store.options().minAisleMm).toBe(550);
    expect(store.options().doorClearanceMm).toBe(900);
    expect(store.options().seed).toBe(7);
    expect(store.options().mode).toBe('swap');

    (root.querySelector('.close-button') as HTMLButtonElement).click();
    expect(store.isOpen()).toBe(false);
  });

  it('shows progress and cancellation while the worker is running', async () => {
    const { fixture, store } = await setup();
    store.open();
    store.phase.set('polling');
    store.state.set({ ...state, status: 'running', progress: 45, resultStatus: null });
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    expect(root.textContent).toContain('45%');
    expect(root.textContent).toContain('Cancelar generación');
    expect(root.querySelector('progress')?.getAttribute('value')).toBe('45');
  });

  it('offers polling recovery after a recoverable connection loss', async () => {
    const { fixture, store } = await setup();
    store.open();
    store.phase.set('failed');
    store.state.set({ ...state, status: 'running', progress: 30, resultStatus: null });
    store.redistributionId.set(state.id);
    store.error.set(new ApiError('No hay conexión con la API.', { status: 0 }));
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const retry = vi.spyOn(store, 'retryPolling');

    const button = [...root.querySelectorAll('button')].find((item) =>
      item.textContent?.includes('Reintentar conexión'),
    );
    expect(button).toBeTruthy();
    button?.click();
    expect(retry).toHaveBeenCalledOnce();
  });

  it('shows infeasibility diagnostics with actionable suggestions', async () => {
    const { fixture, store } = await setup();
    store.open();
    store.phase.set('infeasible');
    store.state.set(state);
    store.diagnostics.set([
      {
        code: 'ITEM_NO_CANDIDATES',
        message: 'Sin posiciones válidas para el armario.',
        suggestion: 'Desbloquea la cama o reduce el armario.',
      },
    ]);
    store.message.set('No existe una distribución válida.');
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    expect(root.textContent).toContain('Diagnóstico');
    expect(root.textContent).toContain('ITEM_NO_CANDIDATES');
    expect(root.textContent).toContain('Desbloquea la cama');
    expect(root.textContent).toContain('Nueva generación');
  });
});
