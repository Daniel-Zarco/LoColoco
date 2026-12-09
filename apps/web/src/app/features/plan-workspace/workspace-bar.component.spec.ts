import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';

import { ApiError } from '../../core/api/api-error';
import type { PlanDto, PlanVersionDto, ProjectDto } from '../../core/api/api.models';
import { DemoSessionService } from '../../core/api/demo-session.service';
import { PlanEditorStore } from '../plan-editor/plan-editor.store';
import { makeTestPlan } from '../plan-editor/plan.test-fixture';
import { OptimizationStore } from './optimization.store';
import { WorkspaceBarComponent } from './workspace-bar.component';
import { WorkspaceStore } from './workspace.store';

const project: ProjectDto = {
  id: 'p1',
  name: 'Proyecto API',
  description: null,
  createdAt: '2026-10-27T10:00:00Z',
  updatedAt: '2026-10-27T10:00:00Z',
};
const plan: PlanDto = {
  id: 'plan1',
  projectId: 'p1',
  canonicalId: 'plan_editor_test',
  name: 'Vivienda de prueba',
  sourceType: 'json',
  sourceRef: null,
  createdAt: '2026-10-27T10:00:00Z',
};
function version(id: string, versionNo: number): PlanVersionDto {
  return {
    id,
    planId: plan.id,
    versionNo,
    parentVersionId: versionNo === 1 ? null : 'v1',
    schemaVersion: '0.1.0',
    catalogVersion: '2026.10',
    contentHash: 'a'.repeat(64),
    createdAt: `2026-10-27T10:0${versionNo}:00Z`,
    createdBy: 'local',
    note: versionNo === 2 ? 'Ajuste del salón' : 'Importación',
  };
}

function setup(mode: 'api' | 'demo' | 'preview' = 'api') {
  const workspace = {
    mode: signal(mode),
    apiAvailable: signal(true),
    connecting: signal(false),
    projects: signal(mode === 'api' ? [project] : []),
    plans: signal(mode === 'api' ? [plan] : []),
    versions: signal(mode === 'api' ? [version('v1', 1), version('v2', 2)] : []),
    selectedProjectId: signal<string | null>(mode === 'api' ? project.id : null),
    selectedPlanId: signal<string | null>(mode === 'api' ? plan.id : null),
    selectedProject: signal(mode === 'api' ? project : null),
    selectedPlan: signal(mode === 'api' ? plan : null),
    activeVersion: signal<PlanVersionDto | null>(mode === 'api' ? version('v2', 2) : null),
    headVersion: signal<PlanVersionDto | null>(mode === 'api' ? version('v2', 2) : null),
    isHistorical: signal(false),
    busy: signal(false),
    canSave: signal(true),
    canExport: signal(true),
    isDemoSession: signal(false),
    versionLabel: signal(mode === 'api' ? 'v2' : 'Demo local'),
    error: signal<ApiError | null>(null),
    message: signal<string | null>(null),
    selectProject: vi.fn(() => of(true)),
    selectPlan: vi.fn(() => of(true)),
    selectVersion: vi.fn(() => of(true)),
    save: vi.fn(() => of(version('v3', 3))),
    exportCurrent: vi.fn(() => of(true)),
    reloadCurrent: vi.fn(() => of(true)),
    publishDemo: vi.fn(() => of(true)),
    loadLocalDemo: vi.fn(() => of(true)),
    connect: vi.fn(() => of(undefined)),
    clearError: vi.fn(),
    clearMessage: vi.fn(),
  };
  const optimization = {
    isRunning: signal(false),
    canStart: signal(true),
    blockingReason: signal<string | null>(null),
    open: vi.fn(),
  };
  const demoSession = {
    clear: vi.fn(),
    reload: vi.fn(),
  };
  TestBed.configureTestingModule({
    imports: [WorkspaceBarComponent],
    providers: [
      PlanEditorStore,
      { provide: WorkspaceStore, useValue: workspace },
      { provide: OptimizationStore, useValue: optimization },
      { provide: DemoSessionService, useValue: demoSession },
    ],
  });
  const editor = TestBed.inject(PlanEditorStore);
  editor.loadPlan(makeTestPlan());
  return {
    fixture: TestBed.createComponent(WorkspaceBarComponent),
    workspace,
    editor,
    optimization,
    demoSession,
  };
}

describe('WorkspaceBarComponent', () => {
  it('saves dirty editor changes and exposes version history', () => {
    const { fixture, workspace, editor } = setup();
    editor.selectFurniture('f_sofa');
    editor.rotateSelected();
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    expect(root.querySelector('.version-badge')?.textContent).toContain('v2');
    expect(root.querySelector('.save-state')?.textContent).toContain('Cambios sin guardar');
    expect(root.textContent).toContain('Historial · 2 versiones');
    const save = root.querySelector('.save-action') as HTMLButtonElement;
    expect(save.textContent).toContain('Guardar versión');
    expect(save.disabled).toBe(false);
    save.click();
    expect(workspace.save).toHaveBeenCalledOnce();

    const historyButtons = root.querySelectorAll('.version-list button');
    (historyButtons[0] as HTMLButtonElement).click();
    expect(workspace.selectVersion).toHaveBeenCalledWith('v2');
  });

  it('renders the compact header without a brand block', () => {
    const { fixture } = setup();
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;

    expect(root.querySelector('.brand')).toBeNull();
    expect(root.querySelector('.wordmark')).toBeNull();
    expect(root.querySelector('.brand-mark')).toBeNull();
    expect(root.textContent).not.toContain('LoColoco');
    expect(root.textContent).not.toContain('Interior planning');
    expect(root.querySelector('.context-controls')).toBeTruthy();
    expect(root.querySelector('.optimize-action')?.textContent).toContain('Optimizar distribución');
    expect(root.querySelector('.connection-badge')?.getAttribute('aria-label')).toContain(
      'Conexión con la API activa',
    );
    expect(root.querySelector('.connection-tooltip')?.getAttribute('role')).toBe('tooltip');
  });

  it('emits view mode changes from the header switch', () => {
    const { fixture } = setup();
    const emitted: string[] = [];
    fixture.componentInstance.viewModeChange.subscribe((mode) => emitted.push(mode));
    fixture.detectChanges();
    const buttons = (fixture.nativeElement as HTMLElement).querySelectorAll<HTMLButtonElement>(
      '.view-switcher button',
    );

    buttons[1]?.click();

    expect(emitted).toEqual(['3d']);
  });

  it('keeps the selected project visible when several projects exist', () => {
    const { fixture, workspace } = setup();
    workspace.projects.set([
      {
        ...project,
        id: 'p0',
        name: 'Proyecto anterior',
      },
      project,
    ]);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const projectSelect = root.querySelectorAll('select')[0] as HTMLSelectElement;

    expect(projectSelect.value).toBe(project.id);
    expect(projectSelect.selectedOptions[0]?.textContent).toContain('Proyecto API');
  });

  it('switches project, plan and version selections', () => {
    const { fixture, workspace } = setup();
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const selects = root.querySelectorAll('select');
    const projectSelect = selects[0] as HTMLSelectElement;
    projectSelect.value = project.id;
    projectSelect.dispatchEvent(new Event('change'));

    const planSelect = selects[1] as HTMLSelectElement;
    planSelect.value = plan.id;
    planSelect.dispatchEvent(new Event('change'));

    const versionSelect = selects[2] as HTMLSelectElement;
    versionSelect.value = 'v1';
    versionSelect.dispatchEvent(new Event('change'));

    expect(workspace.selectProject).toHaveBeenCalledWith(project.id);
    expect(workspace.selectPlan).toHaveBeenCalledWith(plan.id);
    expect(workspace.selectVersion).toHaveBeenCalledWith('v1');
  });

  it('restores selectors when the discard guard cancels navigation', async () => {
    const { fixture, workspace } = setup();
    const secondProject: ProjectDto = {
      ...project,
      id: 'p0',
      name: 'Proyecto anterior',
    };
    const secondPlan: PlanDto = {
      ...plan,
      id: 'plan0',
      projectId: secondProject.id,
      name: 'Plano anterior',
    };
    workspace.projects.set([secondProject, project]);
    workspace.plans.set([secondPlan, plan]);
    workspace.selectProject.mockReturnValue(of(false));
    workspace.selectPlan.mockReturnValue(of(false));
    workspace.selectVersion.mockReturnValue(of(false));
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const selects = root.querySelectorAll('select');

    const projectSelect = selects[0] as HTMLSelectElement;
    projectSelect.value = secondProject.id;
    projectSelect.dispatchEvent(new Event('change'));
    await fixture.whenStable();
    fixture.detectChanges();
    expect(projectSelect.value).toBe(project.id);

    const planSelect = selects[1] as HTMLSelectElement;
    planSelect.value = secondPlan.id;
    planSelect.dispatchEvent(new Event('change'));
    await fixture.whenStable();
    fixture.detectChanges();
    expect(planSelect.value).toBe(plan.id);

    const versionSelect = selects[2] as HTMLSelectElement;
    versionSelect.value = 'v1';
    versionSelect.dispatchEvent(new Event('change'));
    await fixture.whenStable();
    fixture.detectChanges();
    expect(versionSelect.value).toBe('v2');
  });

  it('renders identified demo mode and publishes it through the API', () => {
    const { fixture, workspace } = setup('demo');
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;

    expect(root.textContent).toContain('Modo demo local');
    expect(root.textContent).toContain('no se guardan');
    const publish = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Publicar demo en API'),
    );
    publish?.click();
    expect(workspace.publishDemo).toHaveBeenCalledOnce();
  });

  it('shows a discreet preview status and hides persistent actions', () => {
    const { fixture, workspace } = setup();
    workspace.mode.set('preview');
    workspace.connecting.set(true);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;

    expect(root.querySelector('.context-controls')).toBeTruthy();
    expect(root.querySelector('.save-action')).toBeNull();
    expect(root.querySelector('.connection-badge')?.getAttribute('aria-label')).toContain(
      'Conectando con el servidor',
    );

    workspace.connecting.set(false);
    fixture.detectChanges();
    expect(root.querySelector('.connection-badge')?.getAttribute('aria-label')).toContain(
      'Vista previa local',
    );
  });

  it('offers one discreet retry only after automatic connection retries fail', () => {
    const { fixture, workspace } = setup();
    workspace.mode.set('preview');
    workspace.apiAvailable.set(false);
    workspace.connecting.set(false);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const retry = root.querySelector('.reconnect-action') as HTMLButtonElement | null;

    expect(retry).toBeTruthy();
    retry?.click();
    expect(workspace.connect).toHaveBeenCalledOnce();

    workspace.connecting.set(true);
    fixture.detectChanges();
    expect(root.querySelector('.reconnect-action')).toBeNull();
  });

  it('shows restore only for the public demo session and keeps reset changes', () => {
    const { fixture, workspace } = setup();
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const restoreButton = () =>
      Array.from(root.querySelectorAll<HTMLButtonElement>('.actions-popover button')).find(
        (button) => button.textContent?.includes('Restaurar viviendas originales'),
      );

    expect(restoreButton()).toBeUndefined();
    expect(root.textContent).toContain('Restablecer cambios');

    workspace.isDemoSession.set(true);
    fixture.detectChanges();

    expect(restoreButton()).toBeTruthy();
    expect(root.textContent).toContain('Restablecer cambios');
  });

  it('keeps the session when restore is cancelled and clears it when confirmed', () => {
    const { fixture, workspace, demoSession } = setup();
    workspace.isDemoSession.set(true);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const button = Array.from(
      root.querySelectorAll<HTMLButtonElement>('.actions-popover button'),
    ).find((item) => item.textContent?.includes('Restaurar viviendas originales'));
    expect(button).toBeTruthy();
    const confirm = vi.spyOn(globalThis, 'confirm').mockReturnValue(false);

    button?.click();
    expect(confirm).toHaveBeenCalledOnce();
    const message = String(confirm.mock.calls[0]?.[0] ?? '');
    expect(message).toContain('ambas viviendas');
    expect(message).toContain('versiones guardadas');
    expect(demoSession.clear).not.toHaveBeenCalled();
    expect(demoSession.reload).not.toHaveBeenCalled();

    confirm.mockReturnValue(true);
    button?.click();
    expect(demoSession.clear).toHaveBeenCalledOnce();
    expect(demoSession.reload).toHaveBeenCalledOnce();
    confirm.mockRestore();
  });

  it('blocks restore while saving or while an optimization is running', () => {
    const { fixture, workspace, optimization } = setup();
    workspace.isDemoSession.set(true);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const button = () =>
      Array.from(root.querySelectorAll<HTMLButtonElement>('.actions-popover button')).find((item) =>
        item.textContent?.includes('Restaurar viviendas originales'),
      );

    workspace.busy.set(true);
    fixture.detectChanges();
    expect(button()?.disabled).toBe(true);
    expect(button()?.getAttribute('title')).toContain('guardado en curso');

    workspace.busy.set(false);
    optimization.isRunning.set(true);
    fixture.detectChanges();
    expect(button()?.disabled).toBe(true);
    expect(button()?.getAttribute('title')).toContain('optimización en curso');
  });

  it('shows a version conflict and can reload the head', () => {
    const { fixture, workspace } = setup();
    workspace.error.set(
      new ApiError('La versión base ya no es la cabeza.', {
        status: 409,
        code: 'CONFLICT',
        issues: [{ code: 'STALE', path: 'baseVersionId', message: 'Recarga la cabeza.' }],
      }),
    );
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;

    expect(root.querySelector('[role="alert"]')?.textContent).toContain('CONFLICT');
    expect(root.textContent).toContain('Recarga la cabeza');
    const reload = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Recargar cabeza'),
    );
    reload?.click();
    expect(workspace.reloadCurrent).toHaveBeenCalledOnce();

    const dismiss = root.querySelector('.workspace-message .dismiss') as HTMLButtonElement;
    dismiss.click();
    expect(workspace.clearError).toHaveBeenCalledOnce();
  });
});
