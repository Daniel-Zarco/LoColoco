import { HttpErrorResponse } from '@angular/common/http';

import type { ApiIssueDto, ProblemDetailsDto } from './api.models';

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly issues: ApiIssueDto[];

  constructor(
    message: string,
    options: {
      status?: number;
      code?: string;
      issues?: ApiIssueDto[];
    } = {},
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = options.status ?? 0;
    this.code = options.code ?? 'INTERNAL';
    this.issues = options.issues ?? [];
  }
}

export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) {
    return error;
  }
  if (error instanceof HttpErrorResponse) {
    const problem = error.error as ProblemDetailsDto | string | null;
    if (problem !== null && typeof problem === 'object') {
      return new ApiError(problem.detail ?? problem.title ?? 'La petición no se pudo completar.', {
        status: error.status,
        code: problem.code,
        issues: problem.issues,
      });
    }
    if (typeof problem === 'string' && problem.trim().length > 0) {
      return new ApiError(problem, { status: error.status });
    }
    return new ApiError(
      error.status === 0
        ? 'No se pudo conectar con la API de LoColoco.'
        : `La API respondi? con el estado ${error.status}.`,
      { status: error.status },
    );
  }
  if (error instanceof Error) {
    return new ApiError(error.message);
  }
  return new ApiError('Ha ocurrido un error inesperado.');
}
