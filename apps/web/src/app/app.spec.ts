import { TestBed } from '@angular/core/testing';
import { of, Subject, throwError } from 'rxjs';

import { App } from './app';
import type { MetaDto, PlanDto, PlanVersionDto, ProjectDto } from './core/api/api.models';
import { PlanApiService } from './core/api/plan-api.service';
import { makeTestPlan } from './features/plan-editor/plan.test-fixture';
import { ReferencePlanService } from './features/plan-editor/reference-plan.service';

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
  name: 'Proyecto',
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

const version: PlanVersionDto = {
  id: 'version_1',
  planId: plan.id,
  versionNo: 1,
  parentVersionId: null,
  schemaVersion: '0.1.0',
  catalogVersion: '2026.10',
  contentHash: 'b'.repeat(64),
  createdAt: '2026-10-27T10:00:00Z',
  createdBy: 'local',
  note: null,
};

function makeApi() {
  return {
    getMeta: vi.fn(() => of(meta)),
    listProjects: vi.fn(() => of([project])),
    getProject: vi.fn(() => of({ project, plans: [plan] })),
    getPlan: vi.fn(() => of({ plan, headVersion: version })),
    listVersions: vi.fn(() => of([version])),
    getVersion: vi.fn(() => of(makeTestPlan())),
  };
}

function configure(
  api: ReturnType<typeof makeApi>,
  referenceLoad = vi.fn(() => of(makeTestPlan())),
) {
  TestBed.configureTestingModule({
    imports: [App],
    providers: [
      { provide: PlanApiService, useValue: api },
      { provide: ReferencePlanService, useValue: { load: referenceLoad } },
    ],
  });
  return referenceLoad;
}

describe('App', () => {
  it('loads the API workspace and shows the editor', () => {
    const api = makeApi();
    configure(api);

    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();

    expect(api.getMeta).toHaveBeenCalledOnce();
    expect(fixture.nativeElement.querySelector('app-plan-editor')).toBeTruthy();
    expect(fixture.nativeElement.querySelector('h1')?.textContent).toContain('Vivienda de prueba');
  });

  it('shows a loading state while the API is bootstrapping', () => {
    const api = makeApi();
    const pending = new Subject<MetaDto>();
    api.getMeta.mockReturnValue(pending);
    configure(api);

    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.loading-card')).toBeTruthy();
    const logo = fixture.nativeElement.querySelector('.state-logo') as HTMLImageElement;
    expect(logo).toBeTruthy();
    expect(logo.getAttribute('src')).toBe('/favicon.svg');
    expect(logo.getAttribute('width')).toBe('42');
    expect(logo.getAttribute('height')).toBe('42');
    expect(logo.getAttribute('alt')).toBe('');
    expect(fixture.nativeElement.querySelector('.state-mark')).toBeNull();
    expect(fixture.nativeElement.textContent).toContain('LoColoco');
    expect(fixture.nativeElement.textContent).toContain('Editor de mobiliario');
    expect(fixture.nativeElement.textContent).toContain('Preparando el plano');

    pending.next(meta);
    pending.complete();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('app-plan-editor')).toBeTruthy();
  });

  it('shows a recoverable error when API and demo fixture both fail', () => {
    const api = makeApi();
    api.getMeta.mockReturnValue(throwError(() => new Error('network')));
    const referenceLoad = configure(
      api,
      vi
        .fn()
        .mockReturnValueOnce(throwError(() => new Error('fixture')))
        .mockReturnValue(of(makeTestPlan())),
    );

    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.error-card')).toBeTruthy();
    expect(fixture.nativeElement.textContent).toContain('No se pudieron cargar');

    const retry = fixture.nativeElement.querySelector('.error-card button') as HTMLButtonElement;
    retry.click();
    fixture.detectChanges();

    expect(referenceLoad).toHaveBeenCalledTimes(2);
    expect(fixture.nativeElement.querySelector('app-plan-editor')).toBeTruthy();
  });
});
