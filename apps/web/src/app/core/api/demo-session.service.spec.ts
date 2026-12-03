import { DEMO_SESSION_STORAGE_KEY } from './demo-session.interceptor';
import { DemoSessionService } from './demo-session.service';

describe('DemoSessionService', () => {
  it('removes only the demo session key', () => {
    const service = new DemoSessionService();
    localStorage.setItem(DEMO_SESSION_STORAGE_KEY, 'demo-token');
    localStorage.setItem('unrelated-key', 'keep-me');

    service.clear();

    expect(localStorage.getItem(DEMO_SESSION_STORAGE_KEY)).toBeNull();
    expect(localStorage.getItem('unrelated-key')).toBe('keep-me');
    localStorage.removeItem('unrelated-key');
  });
});
