import { TestBed } from '@angular/core/testing';

import { PlanPreviewComponent } from './plan-preview.component';
import { makeTestPlan } from './plan.test-fixture';

describe('PlanPreviewComponent', () => {
  it('renders a read-only plan and highlights changed furniture', () => {
    TestBed.configureTestingModule({ imports: [PlanPreviewComponent] });
    const fixture = TestBed.createComponent(PlanPreviewComponent);
    fixture.componentRef.setInput('plan', makeTestPlan());
    fixture.componentRef.setInput('highlightIds', new Set(['f_sofa']));
    fixture.componentRef.setInput('label', 'Propuesta');
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    expect(root.querySelectorAll('.preview-rooms polygon')).toHaveLength(3);
    expect(root.querySelectorAll('.preview-furniture g')).toHaveLength(4);
    expect(root.querySelectorAll('.preview-furniture g.highlighted')).toHaveLength(1);
    expect(root.querySelector('figure')?.getAttribute('class')).toContain('plan-preview');
    expect(root.querySelector('figcaption')?.textContent).toContain('Propuesta');
    expect(root.querySelector('svg')?.getAttribute('aria-label')).toContain('Vivienda de prueba');
  });
});
