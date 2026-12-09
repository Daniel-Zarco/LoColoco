import { ChangeDetectionStrategy, Component, inject, type OnInit, signal } from '@angular/core';
import { take } from 'rxjs';

import { PlanEditorComponent } from './features/plan-editor/plan-editor.component';
import { WorkspaceStore } from './features/plan-workspace/workspace.store';

type AppState = 'loading' | 'ready' | 'error';

@Component({
  selector: 'app-root',
  imports: [PlanEditorComponent],
  templateUrl: './app.html',
  styleUrl: './app.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class App implements OnInit {
  private readonly workspace = inject(WorkspaceStore);

  protected readonly state = signal<AppState>('loading');
  protected readonly errorMessage = signal('');

  ngOnInit(): void {
    this.bootstrap();
  }

  protected retry(): void {
    this.bootstrap();
  }

  private bootstrap(): void {
    this.state.set('loading');
    this.errorMessage.set('');
    this.workspace
      .loadPreview()
      .pipe(take(1))
      .subscribe({
        next: () => {
          this.state.set('ready');
          this.workspace.connect().pipe(take(1)).subscribe();
        },
        error: () => {
          this.state.set('error');
          this.errorMessage.set(
            'No se pudieron cargar los planos de ejemplo. Comprueba los recursos de la aplicación y vuelve a intentarlo.',
          );
        },
      });
  }
}
