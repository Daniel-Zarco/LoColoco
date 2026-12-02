import type { HttpInterceptorFn } from '@angular/common/http';

const STORAGE_KEY = 'locoloco.demo.session';
const HEADER = 'X-Demo-Session';

function sessionToken(): string {
  const existing = globalThis.localStorage?.getItem(STORAGE_KEY);
  if (existing) {
    return existing;
  }
  const token = crypto.randomUUID().replaceAll('-', '');
  globalThis.localStorage?.setItem(STORAGE_KEY, token);
  return token;
}

export const demoSessionInterceptor: HttpInterceptorFn = (request, next) =>
  next(
    request.clone({
      setHeaders: { [HEADER]: sessionToken() },
    }),
  );
