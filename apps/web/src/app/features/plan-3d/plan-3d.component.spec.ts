import { TestBed } from '@angular/core/testing';

import { makeTestPlan } from '../plan-editor/plan.test-fixture';
import { Plan3dComponent } from './plan-3d.component';

describe('Plan3dComponent', () => {
  beforeEach(() => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('falls back to 2D when WebGL is unavailable', async () => {
    await TestBed.configureTestingModule({
      imports: [Plan3dComponent],
    }).compileComponents();
    const fixture = TestBed.createComponent(Plan3dComponent);
    fixture.componentRef.setInput('plan', makeTestPlan());
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    const fallback = root.querySelector('.viewer3d-fallback');
    expect(fallback).not.toBeNull();
    expect(fallback?.textContent).toContain('WebGL');

    const exit = vi.fn();
    fixture.componentInstance.exit2d.subscribe(exit);
    const button = fallback?.querySelector('button');
    button?.click();
    expect(exit).toHaveBeenCalledOnce();
  });
});
