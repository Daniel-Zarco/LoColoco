import { TestBed } from '@angular/core/testing';
import { of, Subject, throwError } from 'rxjs';

import { App } from './app';
import { ReferencePlanService } from './features/plan-editor/reference-plan.service';
import { makeTestPlan } from './features/plan-editor/plan.test-fixture';

describe('App', () => {
  it('loads the reference fixture and shows the editor', () => {
    const load = vi.fn().mockReturnValue(of(makeTestPlan()));

    TestBed.configureTestingModule({
      imports: [App],
      providers: [{ provide: ReferencePlanService, useValue: { load } }],
    });

    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();

    expect(load).toHaveBeenCalledOnce();
    expect(fixture.nativeElement.querySelector('app-plan-editor')).toBeTruthy();
    expect(fixture.nativeElement.querySelector('h1')?.textContent).toContain('Vivienda de prueba');
  });

  it('shows a loading state while the fixture is loading', () => {
    const loading = new Subject<ReturnType<typeof makeTestPlan>>();
    const load = vi.fn().mockReturnValue(loading);

    TestBed.configureTestingModule({
      imports: [App],
      providers: [{ provide: ReferencePlanService, useValue: { load } }],
    });

    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.loading-card')).toBeTruthy();
    expect(fixture.nativeElement.textContent).toContain('Preparando el plano');

    loading.next(makeTestPlan());
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('app-plan-editor')).toBeTruthy();
  });

  it('shows a recoverable error state', () => {
    const load = vi
      .fn()
      .mockReturnValueOnce(throwError(() => new Error('network')))
      .mockReturnValueOnce(of(makeTestPlan()));

    TestBed.configureTestingModule({
      imports: [App],
      providers: [{ provide: ReferencePlanService, useValue: { load } }],
    });

    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.error-card')).toBeTruthy();
    expect(fixture.nativeElement.textContent).toContain('No se pudo cargar el plano');

    const retry = fixture.nativeElement.querySelector('.error-card button') as HTMLButtonElement;
    retry.click();
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('app-plan-editor')).toBeTruthy();
  });
});
