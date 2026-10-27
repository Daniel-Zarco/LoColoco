import { HttpClient, HttpHeaders } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { catchError, type Observable, throwError } from 'rxjs';

import type { PlanDocument } from '../../features/plan-editor/plan.models';
import { toApiError } from './api-error';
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

const API_BASE = '/api/v1';

@Injectable({ providedIn: 'root' })
export class PlanApiService {
  private readonly http = inject(HttpClient);

  getMeta(): Observable<MetaDto> {
    return this.request(this.http.get<MetaDto>(`${API_BASE}/meta`));
  }

  listProjects(): Observable<ProjectDto[]> {
    return this.request(this.http.get<ProjectDto[]>(`${API_BASE}/projects`));
  }

  createProject(name: string, description: string | null = null): Observable<ProjectDto> {
    return this.request(this.http.post<ProjectDto>(`${API_BASE}/projects`, { name, description }));
  }

  getProject(projectId: string): Observable<ProjectDetailDto> {
    return this.request(this.http.get<ProjectDetailDto>(`${API_BASE}/projects/${projectId}`));
  }

  importPlan(projectId: string, plan: PlanDocument): Observable<ImportResponseDto> {
    return this.request(
      this.http.post<ImportResponseDto>(`${API_BASE}/projects/${projectId}/plans/import`, plan),
    );
  }

  getPlan(planId: string): Observable<PlanDetailDto> {
    return this.request(this.http.get<PlanDetailDto>(`${API_BASE}/plans/${planId}`));
  }

  listVersions(planId: string): Observable<PlanVersionDto[]> {
    return this.request(this.http.get<PlanVersionDto[]>(`${API_BASE}/plans/${planId}/versions`));
  }

  getVersion(versionId: string): Observable<PlanDocument> {
    return this.request(this.http.get<PlanDocument>(`${API_BASE}/plan-versions/${versionId}`));
  }

  saveVersion(
    planId: string,
    baseVersionId: string,
    plan: PlanDocument,
    note: string | null,
  ): Observable<VersionSaveResponseDto> {
    return this.request(
      this.http.post<VersionSaveResponseDto>(`${API_BASE}/plans/${planId}/versions`, {
        baseVersionId,
        plan,
        note,
      }),
    );
  }

  exportVersion(versionId: string): Observable<Blob> {
    return this.request(
      this.http.get(`${API_BASE}/plan-versions/${versionId}/export`, {
        responseType: 'blob',
      }),
    );
  }

  createRedistribution(
    payload: RedistributionCreateDto,
    idempotencyKey?: string,
  ): Observable<RedistributionCreateResponseDto> {
    const headers =
      idempotencyKey === undefined
        ? undefined
        : new HttpHeaders({ 'Idempotency-Key': idempotencyKey });
    return this.request(
      this.http.post<RedistributionCreateResponseDto>(`${API_BASE}/redistributions`, payload, {
        headers,
      }),
    );
  }

  getRedistribution(redistributionId: string): Observable<RedistributionStateDto> {
    return this.request(
      this.http.get<RedistributionStateDto>(`${API_BASE}/redistributions/${redistributionId}`),
    );
  }

  cancelRedistribution(redistributionId: string): Observable<RedistributionStateDto> {
    return this.request(
      this.http.post<RedistributionStateDto>(
        `${API_BASE}/redistributions/${redistributionId}/cancel`,
        null,
      ),
    );
  }

  listAlternatives(redistributionId: string): Observable<AlternativeDto[]> {
    return this.request(
      this.http.get<AlternativeDto[]>(
        `${API_BASE}/redistributions/${redistributionId}/alternatives`,
      ),
    );
  }

  acceptAlternative(alternativeId: string): Observable<AlternativeAcceptResponseDto> {
    return this.request(
      this.http.post<AlternativeAcceptResponseDto>(
        `${API_BASE}/alternatives/${alternativeId}/accept`,
        null,
      ),
    );
  }

  private request<T>(source: Observable<T>): Observable<T> {
    return source.pipe(catchError((error: unknown) => throwError(() => toApiError(error))));
  }
}
