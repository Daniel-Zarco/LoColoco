import type { HttpInterceptorFn } from '@angular/common/http';

export const DEMO_SESSION_STORAGE_KEY = 'locoloco.demo.session';
const HEADER = 'X-Demo-Session';

function sessionToken(): string {
  const existing = globalThis.localStorage?.getItem(DEMO_SESSION_STORAGE_KEY);
  if (existing) {
    return existing;
  }
  const token = crypto.randomUUID().replaceAll('-', '');
  globalThis.localStorage?.setItem(DEMO_SESSION_STORAGE_KEY, token);
  return token;
}

export const demoSessionInterceptor: HttpInterceptorFn = (request, next) =>
  next(
    request.clone({
      setHeaders: { [HEADER]: sessionToken() },
    }),
  );
