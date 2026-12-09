import { HttpErrorResponse } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom, of, Subject, throwError } from 'rxjs';

import { ApiError } from '../../core/api/api-error';
import type { MetaDto, PlanDto, PlanVersionDto, ProjectDto } from '../../core/api/api.models';
import { PlanApiService } from '../../core/api/plan-api.service';
import { PlanEditorStore } from '../plan-editor/plan-editor.store';
import { ReferencePlanService } from '../plan-editor/reference-plan.service';
import { makeTestPlan } from '../plan-editor/plan.test-fixture';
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

const project: ProjectDto = {
  id: 'project_1',
  name: 'Proyecto API',
  description: null,
  createdAt: '2026-10-27T10:00:00Z',
  updatedAt: '2026-10-27T10:00:00Z',
};

const plan: PlanDto = {
  id: 'plan_1',
  projectId: project.id,
  canonicalId: 'plan_editor_test',
  name: 'Vivienda de prueba',
  sourceType: 'json',
  sourceRef: 'a'.repeat(64),
  createdAt: '2026-10-27T10:00:00Z',
};

function version(id: string, versionNo: number, parent: string | null = null): PlanVersionDto {
  return {
    id,
    planId: plan.id,
    versionNo,
    parentVersionId: parent,
    schemaVersion: '0.1.0',
    catalogVersion: '2026.10',
    contentHash: String(versionNo).repeat(64).slice(0, 64),
    createdAt: `2026-10-27T10:0${versionNo}:00Z`,
    createdBy: 'local',
    note: versionNo === 1 ? 'Importación' : 'Edición',
  };
}

const otherProject: ProjectDto = {
  ...project,
  id: 'project_2',
  name: 'Proyecto anterior',
};

const otherPlan: PlanDto = {
  ...plan,
  id: 'plan_2',
  projectId: otherProject.id,
  name: 'Otro plano',
};

const v1 = version('version_1', 1);
const v2 = version('version_2', 2, v1.id);

const modernPlan: PlanDto = {
  ...plan,
  id: 'plan_modern',
  canonicalId: 'plan_modern_3_bedrooms',
  name: 'Casa moderna — 3 dormitorios',
};

const modernV1: PlanVersionDto = {
  ...v1,
  id: 'version_modern_1',
  planId: modernPlan.id,
};

function makeApi() {
  return {
    getMeta: vi.fn(() => of(meta)),
    listProjects: vi.fn(() => of([project])),
    getProject: vi.fn(() => of({ project, plans: [plan] })),
    createProject: vi.fn(() => of(project)),
    importPlan: vi.fn(() => of({ plan, version: v1, validation: {} })),
    getPlan: vi.fn(() => of({ plan, headVersion: v1 })),
    listVersions: vi.fn(() => of([v1])),
    getVersion: vi.fn(() => of(makeTestPlan())),
    saveVersion: vi.fn(() => of({ version: v2, created: true, validation: {} })),
    exportVersion: vi.fn(() => of(new Blob(['{}']))),
    createRedistribution: vi.fn(),
    getRedistribution: vi.fn(),
    cancelRedistribution: vi.fn(),
    listAlternatives: vi.fn(),
    acceptAlternative: vi.fn(),
  };
}

function referenceExamples() {
  return {
    classic: { ...makeTestPlan(), id: 'preview-classic-doc', name: 'Vivienda clásica' },
    modern: { ...makeTestPlan(), id: 'preview-modern-doc', name: 'Vivienda moderna' },
  };
}

function setup(
  api: ReturnType<typeof makeApi>,
  referenceLoad = vi.fn(() => of(makeTestPlan())),
  loadExamples = vi.fn(() => of(referenceExamples())),
) {
  TestBed.configureTestingModule({
    providers: [
      PlanEditorStore,
      WorkspaceStore,
      { provide: PlanApiService, useValue: api },
      {
        provide: ReferencePlanService,
        useValue: {
          load: referenceLoad,
          loadExamples,
        },
      },
    ],
  });
  return {
    workspace: TestBed.inject(WorkspaceStore),
    editor: TestBed.inject(PlanEditorStore),
    referenceLoad,
    loadExamples,
  };
}

describe('WorkspaceStore', () => {
  it('loads the latest project, plan and head version from the API', async () => {
    const api = makeApi();
    const { workspace, editor } = setup(api);

    await firstValueFrom(workspace.bootstrap());

    expect(api.getMeta).toHaveBeenCalledOnce();
    expect(api.getProject).toHaveBeenCalledWith(project.id);
    expect(api.getVersion).toHaveBeenCalledWith(v1.id);
    expect(workspace.mode()).toBe('api');
    expect(workspace.selectedProjectId()).toBe(project.id);
    expect(workspace.selectedPlanId()).toBe(plan.id);
    expect(workspace.activeVersion()?.id).toBe(v1.id);
    expect(workspace.isHistorical()).toBe(false);
    expect(editor.plan()?.id).toBe('plan_editor_test');
    expect(editor.readOnly()).toBe(false);
  });

  it('marks only the seeded production demo as a demo session', () => {
    const { workspace } = setup(makeApi());
    workspace.mode.set('api');
    workspace.meta.set({ ...meta, environment: 'production' });
    workspace.projects.set([{ ...project, name: 'Viviendas de ejemplo' }]);
    workspace.selectedProjectId.set(project.id);

    expect(workspace.isDemoSession()).toBe(true);

    workspace.meta.set({ ...meta, environment: 'development' });
    expect(workspace.isDemoSession()).toBe(false);

    workspace.meta.set({ ...meta, environment: 'production' });
    workspace.mode.set('demo');
    expect(workspace.isDemoSession()).toBe(false);
  });

  it('loads a read-only local preview with both example homes immediately', async () => {
    const { workspace, editor } = setup(makeApi());

    await firstValueFrom(workspace.loadPreview());

    expect(workspace.mode()).toBe('preview');
    expect(workspace.connecting()).toBe(false);
    expect(workspace.apiAvailable()).toBe(false);
    expect(workspace.plans().map((plan) => plan.name)).toEqual([
      'Vivienda clásica',
      'Vivienda moderna',
    ]);
    expect(workspace.selectedPlan()?.name).toBe('Vivienda clásica');
    expect(workspace.versionLabel()).toBe('Vista previa');
    expect(editor.readOnly()).toBe(true);
    expect(editor.plan()?.name).toBe('Vivienda clásica');
  });

  it('switches preview homes without touching the API', async () => {
    const api = makeApi();
    const { workspace, editor } = setup(api);
    await firstValueFrom(workspace.loadPreview());

    await firstValueFrom(workspace.selectPlan('preview-modern'));

    expect(workspace.selectedPlan()?.name).toBe('Vivienda moderna');
    expect(editor.plan()?.name).toBe('Vivienda moderna');
    expect(editor.readOnly()).toBe(true);
    expect(api.getProject).not.toHaveBeenCalled();
  });

  it('replaces the preview with the real API session when connected', async () => {
    const api = makeApi();
    const { workspace, editor } = setup(api);
    await firstValueFrom(workspace.loadPreview());

    await firstValueFrom(workspace.connect());

    expect(workspace.mode()).toBe('api');
    expect(workspace.connecting()).toBe(false);
    expect(workspace.apiAvailable()).toBe(true);
    expect(workspace.activeVersion()?.id).toBe(v1.id);
    expect(editor.readOnly()).toBe(false);
    expect(api.listProjects).toHaveBeenCalledOnce();
  });

  it('does not start concurrent connection attempts', async () => {
    const api = makeApi();
    const pending = new Subject<MetaDto>();
    api.getMeta.mockReturnValue(pending);
    const { workspace } = setup(api);
    await firstValueFrom(workspace.loadPreview());

    const firstAttempt = firstValueFrom(workspace.connect());
    await firstValueFrom(workspace.connect());

    expect(api.getMeta).toHaveBeenCalledOnce();
    expect(workspace.connecting()).toBe(true);

    pending.next(meta);
    pending.complete();
    await firstAttempt;

    expect(workspace.connecting()).toBe(false);
    expect(api.listProjects).toHaveBeenCalledOnce();
  });

  it('filters projects marked as test and prefers the legitimate example project', async () => {
    const api = makeApi();
    const exampleProject: ProjectDto = {
      ...project,
      id: 'project_example',
      name: 'Viviendas de ejemplo LoColoco',
    };
    const userProject: ProjectDto = {
      ...project,
      id: 'project_user',
      name: '3D Proyecto legítimo 1793783573210-abcd',
      isTest: false,
    };
    const testProject: ProjectDto = {
      ...project,
      id: 'project_test',
      name: 'P7 E2E flujo 1793783573210-47dd53',
      isTest: true,
    };
    const examplePlan: PlanDto = {
      ...plan,
      id: 'plan_example',
      projectId: exampleProject.id,
      canonicalId: 'plan_reference_home',
      name: 'Vivienda de referencia residencial',
    };
    api.listProjects.mockReturnValue(of([userProject, exampleProject, testProject]));
    api.getProject.mockReturnValue(of({ project: exampleProject, plans: [examplePlan] }));
    api.getPlan.mockReturnValue(of({ plan: examplePlan, headVersion: v1 }));
    api.listVersions.mockReturnValue(of([v1]));
    api.getVersion.mockReturnValue(of(makeTestPlan()));
    const { workspace } = setup(api);

    await firstValueFrom(workspace.bootstrap());

    expect(workspace.projects().map((item) => item.name)).toEqual([
      '3D Proyecto legítimo 1793783573210-abcd',
      'Viviendas de ejemplo',
    ]);
    expect(workspace.selectedProjectId()).toBe(exampleProject.id);
    expect(workspace.selectedPlan()?.name).toBe('Vivienda clásica');
    expect(api.getProject).toHaveBeenCalledWith(exampleProject.id);
    expect(api.getProject).not.toHaveBeenCalledWith(testProject.id);
  });

  it('loads and switches between the two example plans of a project', async () => {
    const api = makeApi();
    const modernDocument = {
      ...makeTestPlan(),
      id: 'plan_modern_3_bedrooms',
      name: 'Casa moderna — 3 dormitorios',
    };
    api.getProject.mockReturnValue(of({ project, plans: [modernPlan, plan] }));
    const { workspace, editor } = setup(api);
    await firstValueFrom(workspace.bootstrap());

    expect(workspace.plans().map((item) => item.name)).toEqual([
      'Vivienda moderna',
      'Vivienda de prueba',
    ]);
    expect(workspace.selectedPlanId()).toBe(plan.id);

    api.getPlan.mockReturnValue(of({ plan: modernPlan, headVersion: modernV1 }));
    api.listVersions.mockReturnValue(of([modernV1]));
    api.getVersion.mockReturnValue(of(modernDocument));
    await firstValueFrom(workspace.selectPlan(modernPlan.id));

    expect(workspace.selectedPlanId()).toBe(modernPlan.id);
    expect(workspace.activeVersion()?.id).toBe(modernV1.id);
    expect(editor.plan()?.id).toBe(modernDocument.id);
    expect(editor.plan()?.name).toBe(modernDocument.name);
  });

  it('resets optimization state on context changes and blocks them while running', async () => {
    const api = makeApi();
    const targetDocument = { ...makeTestPlan(), id: 'plan_target', name: 'Plano destino' };
    api.getProject.mockReturnValue(of({ project, plans: [modernPlan, plan] }));
    const { workspace } = setup(api);
    await firstValueFrom(workspace.bootstrap());

    api.getPlan.mockReturnValue(of({ plan: otherPlan, headVersion: v1 }));
    api.listVersions.mockReturnValue(of([v1]));
    api.getVersion.mockReturnValue(of(targetDocument));

    let running = false;
    const reset = vi.fn();
    workspace.registerOptimizationLifecycle(() => running, reset);

    running = true;
    expect(await firstValueFrom(workspace.selectPlan(otherPlan.id))).toBe(false);
    expect(workspace.message()).toContain('generación en curso');
    expect(reset).not.toHaveBeenCalled();

    running = false;
    expect(await firstValueFrom(workspace.selectPlan(otherPlan.id))).toBe(true);
    expect(reset).toHaveBeenCalledOnce();
    expect(workspace.message()).toBeNull();
  });

  it('falls back to an identified local demo when the API is unavailable', async () => {
    const api = makeApi();
    api.getMeta.mockReturnValue(throwError(() => new Error('down')));
    const { workspace, editor } = setup(api);

    await firstValueFrom(workspace.bootstrap());

    expect(workspace.mode()).toBe('demo');
    expect(workspace.apiAvailable()).toBe(false);
    expect(workspace.projects()).toEqual([]);
    expect(workspace.message()).toContain('modo demo local');
    expect(editor.plan()?.name).toBe('Vivienda de prueba');
    expect(editor.readOnly()).toBe(false);
  });

  it('saves edited furniture as a child version and refreshes the head', async () => {
    const api = makeApi();
    const { workspace, editor } = setup(api);
    await firstValueFrom(workspace.bootstrap());
    api.listVersions.mockReturnValue(of([v1, v2]));

    editor.selectFurniture('f_sofa');
    editor.rotateSelected();
    expect(editor.hasChanges()).toBe(true);

    const saved = await firstValueFrom(workspace.save('Mover sofá'));

    expect(api.saveVersion).toHaveBeenCalledWith(
      plan.id,
      v1.id,
      expect.objectContaining({ id: 'plan_editor_test' }),
      'Mover sofá',
    );
    expect(saved.id).toBe(v2.id);
    expect(workspace.activeVersion()?.id).toBe(v2.id);
    expect(workspace.versions()).toHaveLength(2);
    expect(workspace.isHistorical()).toBe(false);
    expect(editor.hasChanges()).toBe(false);
    expect(workspace.message()).toContain('v2');
  });

  it('reports a stale base conflict without discarding local changes', async () => {
    const api = makeApi();
    const { workspace, editor } = setup(api);
    await firstValueFrom(workspace.bootstrap());
    api.saveVersion.mockReturnValue(
      throwError(
        () =>
          new HttpErrorResponse({
            status: 409,
            error: { code: 'CONFLICT', detail: 'La versión base ya no es la cabeza.' },
          }),
      ),
    );
    editor.selectFurniture('f_sofa');
    editor.rotateSelected();

    await expect(firstValueFrom(workspace.save())).rejects.toBeInstanceOf(ApiError);

    expect(workspace.error()?.status).toBe(409);
    expect(workspace.error()?.code).toBe('CONFLICT');
    expect(editor.hasChanges()).toBe(true);
    expect(workspace.activeVersion()?.id).toBe(v1.id);
  });

  it('opens historical versions read-only', async () => {
    const api = makeApi();
    api.getPlan.mockReturnValue(of({ plan, headVersion: v2 }));
    api.listVersions.mockReturnValue(of([v1, v2]));
    api.getVersion.mockReturnValue(of(makeTestPlan()));
    const { workspace, editor } = setup(api);
    await firstValueFrom(workspace.bootstrap());

    await firstValueFrom(workspace.selectVersion(v1.id));
    editor.selectFurniture('f_sofa');
    const result = editor.rotateSelected();

    expect(workspace.isHistorical()).toBe(true);
    expect(workspace.headVersion()?.id).toBe(v2.id);
    expect(editor.readOnly()).toBe(true);
    expect(result.ok).toBe(false);
    expect(editor.notice()?.message).toContain('solo lectura');
  });

  it('publishes an API-backed demo when projects exist but contain no plans', async () => {
    const api = makeApi();
    api.listProjects.mockReturnValue(of([]));
    const { workspace } = setup(api);
    await firstValueFrom(workspace.bootstrap());
    expect(workspace.mode()).toBe('demo');

    api.getPlan.mockReturnValue(of({ plan, headVersion: v1 }));
    const published = await firstValueFrom(workspace.publishDemo());

    expect(published).toBe(true);
    expect(api.createProject).toHaveBeenCalledOnce();
    expect(api.importPlan).toHaveBeenCalledOnce();
    expect(workspace.mode()).toBe('api');
    expect(workspace.projects()).toHaveLength(1);
    expect(workspace.activeVersion()?.id).toBe(v1.id);
  });

  it('keeps the current selection when another project fails to load', async () => {
    const api = makeApi();
    const { workspace, editor } = setup(api);
    await firstValueFrom(workspace.bootstrap());
    const previousPlan = workspace.selectedPlanId();
    api.getProject.mockReturnValue(of({ project: otherProject, plans: [otherPlan] }));
    api.getPlan.mockReturnValue(throwError(() => new Error('network down')));

    await expect(firstValueFrom(workspace.selectProject(otherProject.id))).rejects.toBeInstanceOf(
      ApiError,
    );

    expect(workspace.selectedProjectId()).toBe(project.id);
    expect(workspace.selectedPlanId()).toBe(previousPlan);
    expect(workspace.plans().map((item) => item.id)).toEqual([plan.id]);
    expect(editor.plan()?.id).toBe('plan_editor_test');
    expect(workspace.error()).not.toBeNull();
  });

  it('keeps demo mode intact when publishing it fails', async () => {
    const api = makeApi();
    api.listProjects.mockReturnValue(of([]));
    const { workspace, editor } = setup(api);
    await firstValueFrom(workspace.bootstrap());
    api.getPlan.mockReturnValue(throwError(() => new Error('network down')));

    await expect(firstValueFrom(workspace.publishDemo())).rejects.toBeInstanceOf(ApiError);

    expect(workspace.mode()).toBe('demo');
    expect(workspace.projects()).toEqual([]);
    expect(workspace.selectedProjectId()).toBeNull();
    expect(editor.plan()?.name).toBe('Vivienda de prueba');
    expect(workspace.error()).not.toBeNull();
  });

  it('guards project, plan, demo and reload navigation when there are local edits', async () => {
    const api = makeApi();
    const { workspace, editor } = setup(api);
    await firstValueFrom(workspace.bootstrap());
    editor.selectFurniture('f_sofa');
    editor.rotateSelected();
    api.getProject.mockReturnValue(of({ project: otherProject, plans: [otherPlan] }));
    const guard = vi.spyOn(workspace, 'confirmDiscard').mockReturnValue(false);

    expect(await firstValueFrom(workspace.selectProject(otherProject.id))).toBe(false);
    expect(await firstValueFrom(workspace.selectPlan(otherPlan.id))).toBe(false);
    expect(await firstValueFrom(workspace.loadLocalDemo())).toBe(false);
    expect(await firstValueFrom(workspace.reloadCurrent())).toBe(false);

    expect(guard).toHaveBeenCalledTimes(4);
    expect(api.getVersion).toHaveBeenCalledTimes(1);
    expect(workspace.selectedProjectId()).toBe(project.id);
    expect(workspace.selectedPlanId()).toBe(plan.id);
    expect(editor.hasChanges()).toBe(true);
    guard.mockRestore();
  });

  it('asks before discarding local edits on a version switch', async () => {
    const api = makeApi();
    api.getPlan.mockReturnValue(of({ plan, headVersion: v2 }));
    api.listVersions.mockReturnValue(of([v1, v2]));
    const { workspace, editor } = setup(api);
    await firstValueFrom(workspace.bootstrap());
    editor.selectFurniture('f_sofa');
    editor.rotateSelected();
    const confirm = vi.spyOn(globalThis, 'confirm').mockReturnValue(false);

    const changed = await firstValueFrom(workspace.selectVersion(v1.id));

    expect(changed).toBe(false);
    expect(confirm).toHaveBeenCalledOnce();
    expect(editor.hasChanges()).toBe(true);
    confirm.mockRestore();
  });
});
