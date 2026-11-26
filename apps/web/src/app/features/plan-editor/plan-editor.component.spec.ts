import { TestBed, type ComponentFixture } from '@angular/core/testing';

import { OptimizationStore } from '../plan-workspace/optimization.store';
import { PlanEditorComponent } from './plan-editor.component';
import { PlanEditorStore } from './plan-editor.store';
import { makeTestPlan } from './plan.test-fixture';

describe('PlanEditorComponent', () => {
  let fixture: ComponentFixture<PlanEditorComponent>;
  let store: PlanEditorStore;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PlanEditorComponent],
    }).compileComponents();
    store = TestBed.inject(PlanEditorStore);
    store.loadPlan(makeTestPlan());
    fixture = TestBed.createComponent(PlanEditorComponent);
    fixture.detectChanges();
  });

  function query<T extends Element>(selector: string): T {
    const element = (fixture.nativeElement as HTMLElement).querySelector<T>(selector);
    if (element === null) {
      throw new Error(`missing element ${selector}`);
    }
    return element;
  }

  function buttonByText(text: string): HTMLButtonElement {
    const buttons = Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button'));
    const button = buttons.find((item) => item.textContent?.includes(text));
    if (button === undefined) {
      throw new Error(`missing button ${text}`);
    }
    return button;
  }

  it('renders the redesigned editor shell and contextual inspector', () => {
    expect(query('h1').textContent).toContain('Vivienda de prueba');
    expect(query('.canvas-tools').getAttribute('role')).toBe('toolbar');
    expect(query('.plan-canvas')).toBeTruthy();
    expect((fixture.nativeElement as HTMLElement).querySelectorAll('.room-card')).toHaveLength(3);
    expect(
      (fixture.nativeElement as HTMLElement).querySelector('app-furniture-inspector'),
    ).toBeNull();
    expect(query('[aria-label="Deshacer"]')).toBeTruthy();
    const viewButtons = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll<HTMLButtonElement>(
        '.view-switcher button',
      ),
    );
    expect(viewButtons.map((button) => button.textContent?.trim())).toEqual(['2D', '3D']);
    expect(viewButtons[0]?.getAttribute('aria-pressed')).toBe('true');
    expect(viewButtons[1]?.getAttribute('aria-pressed')).toBe('false');
  });

  it('selects a room and rejects a third selection', () => {
    const rooms = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll<HTMLButtonElement>('.room-card'),
    );
    rooms[0]!.click();
    rooms[1]!.click();
    fixture.detectChanges();
    expect(store.selectedRoomIds()).toHaveLength(2);

    rooms[2]!.click();
    fixture.detectChanges();
    expect(store.selectedRoomIds()).toHaveLength(2);
    expect(query('.editor-notice').textContent).toContain('dos habitaciones');
  });

  it('edits dimensions and undoes the change', () => {
    store.selectFurniture('f_sofa');
    fixture.detectChanges();

    const widthInput = query<HTMLInputElement>('input[type="number"]');
    expect(widthInput.value).toBe('1800');
    widthInput.value = '2000';
    widthInput.dispatchEvent(new Event('change'));
    fixture.detectChanges();
    expect(store.selectedFurniture()?.pose.widthMm).toBe(2000);

    query<HTMLButtonElement>('[aria-label="Deshacer"]').click();
    fixture.detectChanges();
    expect(store.selectedFurniture()?.pose.widthMm).toBe(1800);
    expect(store.canRedo()).toBe(true);
  });

  it('rotates with the inspector and keyboard shortcuts', () => {
    store.selectFurniture('f_sofa');
    fixture.detectChanges();

    buttonByText('Girar +90°').click();
    fixture.detectChanges();
    expect(store.selectedFurniture()?.pose.rotationDeg).toBe(90);

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'r' }));
    expect(store.selectedFurniture()?.pose.rotationDeg).toBe(180);
  });

  it('locks and unlocks a furniture item', () => {
    store.selectFurniture('f_sofa');
    fixture.detectChanges();

    query<HTMLButtonElement>('.lock-button').click();
    fixture.detectChanges();
    expect(store.selectedFurniture()?.locked).toBe(true);
    expect(query<HTMLInputElement>('input[type="number"]').disabled).toBe(true);

    query<HTMLButtonElement>('.lock-button').click();
    fixture.detectChanges();
    expect(store.selectedFurniture()?.locked).toBe(false);
    expect(query<HTMLInputElement>('input[type="number"]').disabled).toBe(false);
  });

  it('keeps structural controls out of the editor', () => {
    expect(
      (fixture.nativeElement as HTMLElement).querySelectorAll('button').length,
    ).toBeGreaterThan(0);
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'La estructura del plano no se edita',
    );
    expect((fixture.nativeElement as HTMLElement).querySelector('input[type="file"]')).toBeNull();
  });

  it('exposes labeled touch controls for nudging a selected furniture item', () => {
    store.selectFurniture('f_sofa');
    fixture.detectChanges();

    expect(query('[aria-label="Mover a la izquierda 50 milímetros"]')).toBeTruthy();
    expect(query('[aria-label="Mover abajo 50 milímetros"]')).toBeTruthy();
    expect(query('[aria-label="Mover la vista"]')).toBeTruthy();
  });

  it('states clearly that changes are local and unsaved', () => {
    expect(query('.connection-badge').getAttribute('aria-label')).toContain('demo local');
    expect(query('.save-state').textContent).toContain('Demo local');
    expect(query('.canvas-heading').textContent).toContain('Vivienda de prueba');

    store.selectFurniture('f_sofa');
    store.rotateSelected();
    fixture.detectChanges();

    expect(store.hasChanges()).toBe(true);
    expect(query('.save-state').textContent).toContain('Demo local');
  });

  it('presents geometry warnings as local and orientative', () => {
    store.selectFurniture('f_table');
    store.beginDrag('f_table');
    store.dragTo(1200, 500);
    store.endDrag();
    fixture.detectChanges();

    expect(query('.preview-note').textContent).toContain('orientativas');
    expect(query('.preview-note').textContent).toContain('validación definitiva');
    expect(query('.issues').textContent).toContain('Aviso orientativo');
  });

  it('keeps generation disabled in demo mode and opens the accessible dialog', () => {
    store.selectRoom('room_living');
    fixture.detectChanges();
    const generate = buttonByText('Optimizar distribución');
    expect(generate.disabled).toBe(true);

    TestBed.inject(OptimizationStore).open();
    fixture.detectChanges();

    const dialog = query('[role="dialog"]');
    expect(dialog.getAttribute('aria-modal')).toBe('true');
    expect(dialog.textContent).toContain('Generar alternativas');
    expect(dialog.textContent).toContain('Publica el demo');
  });

  it('protects unsaved changes when the page is reloaded or closed', () => {
    store.selectFurniture('f_sofa');
    store.rotateSelected();
    const dirtyEvent = new Event('beforeunload', { cancelable: true }) as BeforeUnloadEvent;
    window.dispatchEvent(dirtyEvent);
    expect(dirtyEvent.defaultPrevented).toBe(true);

    store.reset();
    const cleanEvent = new Event('beforeunload', { cancelable: true }) as BeforeUnloadEvent;
    window.dispatchEvent(cleanEvent);
    expect(cleanEvent.defaultPrevented).toBe(false);
  });

  it('marks API versions as read-only and blocks resetting them', () => {
    store.setReadOnly(true);
    fixture.detectChanges();

    expect(query('.readonly-badge').textContent).toContain('Solo lectura');
    expect(buttonByText('Restablecer cambios').disabled).toBe(true);
  });

  it('shows an explicit empty state when no plan is loaded', () => {
    TestBed.resetTestingModule();
    TestBed.configureTestingModule({
      imports: [PlanEditorComponent],
      providers: [{ provide: PlanEditorStore, useValue: new PlanEditorStore() }],
    });
    const emptyFixture = TestBed.createComponent(PlanEditorComponent);
    emptyFixture.detectChanges();

    expect((emptyFixture.nativeElement as HTMLElement).querySelector('.editor-empty')).toBeTruthy();
    expect((emptyFixture.nativeElement as HTMLElement).textContent).toContain(
      'No hay un plano cargado',
    );
  });
});
