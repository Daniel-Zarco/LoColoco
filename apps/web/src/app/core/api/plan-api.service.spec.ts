import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';

import { ApiError } from './api-error';
import type {
  AlternativeAcceptResponseDto,
  AlternativeDto,
  ImportResponseDto,
  MetaDto,
  PlanDetailDto,
  PlanVersionDto,
  ProjectDetailDto,
  ProjectDto,
  RedistributionCreateDto,
  RedistributionCreateResponseDto,
  RedistributionStateDto,
  VersionSaveResponseDto,
} from './api.models';
import { PlanApiService } from './plan-api.service';
import { makeTestPlan } from '../../features/plan-editor/plan.test-fixture';

const BASE = '/api/v1';

describe('PlanApiService', () => {
  let service: PlanApiService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(PlanApiService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('loads meta, projects, project detail, plans and versions', async () => {
    const metaPromise = firstValueFrom(service.getMeta());
    http.expectOne(`${BASE}/meta`).flush({ apiVersion: '0.1.0' } as MetaDto);
    expect((await metaPromise).apiVersion).toBe('0.1.0');

    const projectsPromise = firstValueFrom(service.listProjects());
    http.expectOne(`${BASE}/projects`).flush([{ id: 'p1' } as ProjectDto]);
    expect((await projectsPromise)[0]?.id).toBe('p1');

    const projectPromise = firstValueFrom(service.getProject('p1'));
    http.expectOne(`${BASE}/projects/p1`).flush({ project: { id: 'p1' } } as ProjectDetailDto);
    expect((await projectPromise).project.id).toBe('p1');

    const planPromise = firstValueFrom(service.getPlan('plan1'));
    http.expectOne(`${BASE}/plans/plan1`).flush({ plan: { id: 'plan1' } } as PlanDetailDto);
    expect((await planPromise).plan.id).toBe('plan1');

    const versionsPromise = firstValueFrom(service.listVersions('plan1'));
    http.expectOne(`${BASE}/plans/plan1/versions`).flush([{ id: 'v1' } as PlanVersionDto]);
    expect((await versionsPromise)[0]?.id).toBe('v1');

    const documentPromise = firstValueFrom(service.getVersion('v1'));
    http.expectOne(`${BASE}/plan-versions/v1`).flush(makeTestPlan());
    expect((await documentPromise).name).toBe('Vivienda de prueba');
  });

  it('creates projects, imports plans and saves child versions', async () => {
    const createPromise = firstValueFrom(service.createProject('Demo', 'desc'));
    const create = http.expectOne({ method: 'POST', url: `${BASE}/projects` });
    expect(create.request.body).toEqual({ name: 'Demo', description: 'desc' });
    create.flush({ id: 'p1' } as ProjectDto);
    expect((await createPromise).id).toBe('p1');

    const plan = makeTestPlan();
    const importPromise = firstValueFrom(service.importPlan('p1', plan));
    const imported = http.expectOne({ method: 'POST', url: `${BASE}/projects/p1/plans/import` });
    expect(imported.request.body).toEqual(plan);
    imported.flush({ plan: { id: 'plan1' }, version: { id: 'v1' } } as ImportResponseDto);
    expect((await importPromise).version.id).toBe('v1');

    const savePromise = firstValueFrom(service.saveVersion('plan1', 'v1', plan, 'nota'));
    const saved = http.expectOne({ method: 'POST', url: `${BASE}/plans/plan1/versions` });
    expect(saved.request.body).toEqual({ baseVersionId: 'v1', plan, note: 'nota' });
    saved.flush({ version: { id: 'v2' }, created: true } as VersionSaveResponseDto);
    expect((await savePromise).version.id).toBe('v2');
  });

  it('exports canonical JSON as a blob', async () => {
    const promise = firstValueFrom(service.exportVersion('v1'));
    const request = http.expectOne(`${BASE}/plan-versions/v1/export`);
    expect(request.request.responseType).toBe('blob');
    request.flush(new Blob(['{"id":"plan"}'], { type: 'application/json' }));

    expect((await promise).size).toBeGreaterThan(0);
  });

  it('creates and tracks redistributions with idempotency headers', async () => {
    const payload: RedistributionCreateDto = {
      planVersionId: 'v1',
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
    };
    const createPromise = firstValueFrom(service.createRedistribution(payload, 'key-1'));
    const create = http.expectOne({ method: 'POST', url: `${BASE}/redistributions` });
    expect(create.request.body).toEqual(payload);
    expect(create.request.headers.get('Idempotency-Key')).toBe('key-1');
    create.flush({
      jobId: 'job1',
      redistributionId: 'r1',
      status: 'queued',
      pollAfterMs: 1000,
    } as RedistributionCreateResponseDto);
    expect((await createPromise).redistributionId).toBe('r1');

    const statePromise = firstValueFrom(service.getRedistribution('r1'));
    http.expectOne(`${BASE}/redistributions/r1`).flush({ id: 'r1' } as RedistributionStateDto);
    expect((await statePromise).id).toBe('r1');

    const cancelPromise = firstValueFrom(service.cancelRedistribution('r1'));
    const cancel = http.expectOne({ method: 'POST', url: `${BASE}/redistributions/r1/cancel` });
    cancel.flush({ id: 'r1', status: 'cancelled' } as RedistributionStateDto);
    expect((await cancelPromise).status).toBe('cancelled');
  });

  it('lists and accepts alternatives', async () => {
    const listPromise = firstValueFrom(service.listAlternatives('r1'));
    http
      .expectOne(`${BASE}/redistributions/r1/alternatives`)
      .flush([{ id: 'a1' } as AlternativeDto]);
    expect((await listPromise)[0]?.id).toBe('a1');

    const acceptPromise = firstValueFrom(service.acceptAlternative('a1'));
    const accept = http.expectOne({ method: 'POST', url: `${BASE}/alternatives/a1/accept` });
    expect(accept.request.body).toBeNull();
    accept.flush({
      alternativeId: 'a1',
      version: { id: 'v2' },
      created: true,
    } as AlternativeAcceptResponseDto);
    expect((await acceptPromise).version.id).toBe('v2');
  });

  it('normalizes RFC 7807 errors into ApiError', async () => {
    const promise = firstValueFrom(service.saveVersion('plan1', 'v1', makeTestPlan(), null));
    http.expectOne(`${BASE}/plans/plan1/versions`).flush(
      {
        status: 409,
        code: 'CONFLICT',
        detail: 'La versión base no es la cabeza.',
        issues: [{ code: 'STALE', path: 'baseVersionId', message: 'Recarga.' }],
      },
      { status: 409, statusText: 'Conflict' },
    );

    await expect(promise).rejects.toMatchObject({
      status: 409,
      code: 'CONFLICT',
      message: 'La versión base no es la cabeza.',
      issues: [{ code: 'STALE', path: 'baseVersionId', message: 'Recarga.' }],
    });
  });

  it('normalizes network failures', async () => {
    const promise = firstValueFrom(service.listProjects());
    http.expectOne(`${BASE}/projects`).error(new ProgressEvent('error'));

    await expect(promise).rejects.toBeInstanceOf(ApiError);
    await expect(promise).rejects.toMatchObject({ status: 0 });
  });
});
