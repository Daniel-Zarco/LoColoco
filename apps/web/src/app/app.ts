import { ChangeDetectionStrategy, Component, inject, type OnInit, signal } from '@angular/core';
import { take } from 'rxjs';

import { PlanEditorComponent } from './features/plan-editor/plan-editor.component';
import { PlanEditorStore } from './features/plan-editor/plan-editor.store';
import { ReferencePlanService } from './features/plan-editor/reference-plan.service';

type AppState = 'loading' | 'ready' | 'error';

@Component({
  selector: 'app-root',
  imports: [PlanEditorComponent],
  templateUrl: './app.html',
  styleUrl: './app.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class App implements OnInit {
  private readonly referencePlan = inject(ReferencePlanService);
  private readonly store = inject(PlanEditorStore);

  protected readonly state = signal<AppState>('loading');
  protected readonly errorMessage = signal('');

  ngOnInit(): void {
    this.loadReferencePlan();
  }

  protected retry(): void {
    this.loadReferencePlan();
  }

  private loadReferencePlan(): void {
    this.state.set('loading');
    this.errorMessage.set('');
    this.referencePlan
      .load()
      .pipe(take(1))
      .subscribe({
        next: (plan) => {
          this.store.loadPlan(plan);
          this.state.set('ready');
        },
        error: () => {
          this.state.set('error');
          this.errorMessage.set(
            'No se pudo cargar el plano de referencia. Comprueba el servidor y vuelve a intentarlo.',
          );
        },
      });
  }
}
