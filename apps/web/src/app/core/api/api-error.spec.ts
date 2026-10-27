import { HttpErrorResponse } from '@angular/common/http';

import { ApiError, toApiError } from './api-error';

describe('toApiError', () => {
  it('returns an existing ApiError unchanged', () => {
    const error = new ApiError('boom', { status: 409, code: 'CONFLICT' });
    expect(toApiError(error)).toBe(error);
  });

  it('maps a string HTTP error body', () => {
    const error = toApiError(
      new HttpErrorResponse({ status: 502, statusText: 'Bad Gateway', error: 'upstream down' }),
    );
    expect(error.status).toBe(502);
    expect(error.message).toBe('upstream down');
  });

  it('maps a network failure without a body', () => {
    const error = toApiError(new HttpErrorResponse({ status: 0 }));
    expect(error.code).toBe('INTERNAL');
    expect(error.message).toContain('No se pudo conectar');
  });

  it('maps generic errors and unknown values', () => {
    expect(toApiError(new Error('fallo')).message).toBe('fallo');
    expect(toApiError({ unexpected: true }).message).toContain('inesperado');
  });
});
