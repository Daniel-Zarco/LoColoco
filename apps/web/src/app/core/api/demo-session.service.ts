import { Injectable } from '@angular/core';

import { DEMO_SESSION_STORAGE_KEY } from './demo-session.interceptor';

@Injectable({ providedIn: 'root' })
export class DemoSessionService {
  clear(): void {
    globalThis.localStorage?.removeItem(DEMO_SESSION_STORAGE_KEY);
  }

  reload(): void {
    globalThis.location.reload();
  }
}
