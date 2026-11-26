import { TestBed, type ComponentFixture } from '@angular/core/testing';

import { PlanCanvasComponent } from './plan-canvas.component';
import { PlanEditorStore } from './plan-editor.store';
import { makeTestPlan } from './plan.test-fixture';

describe('PlanCanvasComponent', () => {
  let store: PlanEditorStore;
  let fixture: ComponentFixture<PlanCanvasComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PlanCanvasComponent],
    }).compileComponents();
    store = TestBed.inject(PlanEditorStore);
    store.loadPlan(makeTestPlan());
    fixture = TestBed.createComponent(PlanCanvasComponent);
    fixture.detectChanges();
  });

  function root(): HTMLElement {
    return fixture.nativeElement as HTMLElement;
  }

  function pointerEvent(
    type: string,
    options: {
      pointerId: number;
      pointerType: string;
      clientX: number;
      clientY: number;
      button?: number;
    },
  ): MouseEvent {
    const event = new MouseEvent(type, {
      bubbles: true,
      cancelable: true,
      clientX: options.clientX,
      clientY: options.clientY,
      button: options.button ?? 0,
    });
    Object.defineProperties(event, {
      pointerId: { value: options.pointerId },
      pointerType: { value: options.pointerType },
    });
    return event;
  }

  function mockCanvasRect(): void {
    const svg = root().querySelector('svg') as SVGSVGElement;
    vi.spyOn(svg, 'getBoundingClientRect').mockReturnValue({
      x: 0,
      y: 0,
      top: 0,
      left: 0,
      right: 900,
      bottom: 600,
      width: 900,
      height: 600,
      toJSON: () => ({}),
    } as DOMRect);
  }

  it('renders rooms, walls, doors, windows and furniture from the plan', () => {
    expect(root().querySelectorAll('.room-shape')).toHaveLength(3);
    expect(root().querySelectorAll('.wall')).toHaveLength(4);
    expect(root().querySelectorAll('.opening')).toHaveLength(4);
    expect(root().querySelectorAll('.opening-window')).toHaveLength(1);
    expect(root().querySelectorAll('.opening-passage')).toHaveLength(1);
    expect(root().querySelectorAll('.door-leaf')).toHaveLength(2);
    expect(root().querySelectorAll('.furniture')).toHaveLength(4);
    expect(root().querySelectorAll('.lock-badge')).toHaveLength(1);
    expect(root().querySelector('svg')?.getAttribute('viewBox')).toBeTruthy();
    expect(root().querySelector('[aria-label^="Sofá"]')).toBeTruthy();
  });

  it('centers openings on their wall and swings leaves into the served room', () => {
    const firstDoor = root().querySelector('.opening-door') as SVGRectElement;
    expect(Number(firstDoor.getAttribute('x'))).toBe(-400);

    const leaves = root().querySelectorAll('.door-leaf');
    for (const leaf of leaves) {
      const y1 = Number(leaf.getAttribute('y1'));
      const y2 = Number(leaf.getAttribute('y2'));
      expect(y2).toBeLessThan(y1);
    }
  });

  it('selects a furniture item and a room from the SVG', () => {
    const sofa = root().querySelector('.furniture') as SVGGElement;
    sofa.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    fixture.detectChanges();
    expect(store.selectedFurnitureId()).toBe('f_sofa');

    const room = root().querySelector('.room-shape') as SVGPolygonElement;
    room.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    fixture.detectChanges();
    expect(store.selectedRoomIds()).toEqual(['room_living']);
  });

  it('supports zoom, fit-to-screen and pan', () => {
    const component = fixture.componentInstance;
    const initialViewBox = root().querySelector('svg')?.getAttribute('viewBox');

    component.zoomIn();
    fixture.detectChanges();
    expect(component.zoom()).toBeGreaterThan(1);
    expect(root().querySelector('svg')?.getAttribute('viewBox')).not.toBe(initialViewBox);
    expect(root().querySelector('.zoom-value')?.textContent).toContain('120');

    component.pan.set({ x: 500, y: 300 });
    fixture.detectChanges();
    const pannedViewBox = root().querySelector('svg')?.getAttribute('viewBox');

    component.fit();
    fixture.detectChanges();
    expect(component.zoom()).toBe(1);
    expect(component.pan()).toEqual({ x: 0, y: 0 });
    expect(root().querySelector('svg')?.getAttribute('viewBox')).not.toBe(pannedViewBox);
  });

  it('pans with the hand tool pointer gesture', () => {
    mockCanvasRect();
    store.togglePanMode();
    fixture.detectChanges();
    const svg = root().querySelector('svg') as SVGSVGElement;

    svg.dispatchEvent(
      pointerEvent('pointerdown', {
        pointerId: 1,
        pointerType: 'mouse',
        clientX: 100,
        clientY: 100,
      }),
    );
    svg.dispatchEvent(
      pointerEvent('pointermove', {
        pointerId: 1,
        pointerType: 'mouse',
        clientX: 180,
        clientY: 150,
      }),
    );
    svg.dispatchEvent(
      pointerEvent('pointerup', {
        pointerId: 1,
        pointerType: 'mouse',
        clientX: 180,
        clientY: 150,
      }),
    );

    expect(fixture.componentInstance.pan().x).not.toBe(0);
    expect(fixture.componentInstance.pan().y).not.toBe(0);
  });

  it('zooms with a two-finger pinch gesture', () => {
    const svg = root().querySelector('svg') as SVGSVGElement;

    svg.dispatchEvent(
      pointerEvent('pointerdown', {
        pointerId: 1,
        pointerType: 'touch',
        clientX: 100,
        clientY: 100,
      }),
    );
    svg.dispatchEvent(
      pointerEvent('pointerdown', {
        pointerId: 2,
        pointerType: 'touch',
        clientX: 200,
        clientY: 100,
      }),
    );
    svg.dispatchEvent(
      pointerEvent('pointermove', {
        pointerId: 2,
        pointerType: 'touch',
        clientX: 300,
        clientY: 100,
      }),
    );

    expect(fixture.componentInstance.zoom()).toBeGreaterThan(1);
  });

  it('exposes accessible furniture descriptions and controls', () => {
    expect(root().querySelector('.plan-canvas')?.getAttribute('role')).toBe('application');
    expect(root().querySelector('.furniture')?.getAttribute('aria-label')).toContain('Sofá');
    expect(root().querySelector('[aria-label="Acercar"]')).toBeTruthy();
    expect(root().querySelector('[aria-label="Alejar"]')).toBeTruthy();
    expect(root().querySelector('[aria-label="Ajustar a pantalla"]')).toBeTruthy();
  });
});
