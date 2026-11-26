import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

import {
  generate,
  openGeneration,
  openSeededProject,
  seedReferenceProject,
  selectRooms,
  setAlternatives,
  waitForAlternatives,
} from './support/flow';

test('la vista 3D perezosa conserva la geometría y la alternativa 2D', async ({
  page,
  request,
}) => {
  const seeded = await seedReferenceProject(request, '3D Fase 1');
  await page.setViewportSize({ width: 1440, height: 900 });
  await openSeededProject(page, seeded);

  const selector = page.locator('.view-switcher');
  await expect(selector).toBeVisible();
  await expect(selector.getByRole('button', { name: '2D', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expect(page.locator('app-plan-canvas')).toBeVisible();

  await selector.getByRole('button', { name: '3D', exact: true }).click();
  await expect(page.locator('app-plan-3d')).toBeVisible({ timeout: 30_000 });
  await expect(page.locator('.viewer3d-fallback')).toHaveCount(0);
  await expect(page.locator('app-plan-3d canvas')).toBeVisible();
  await expect(page.locator('app-plan-canvas')).toBeHidden();
  await expect(page.getByRole('button', { name: 'Optimizar distribución' })).toBeVisible();

  const viewer = page.locator('.viewer3d');
  await expect(viewer).toHaveAttribute('data-wall-mode', 'smart');
  await expect(viewer).toHaveAttribute('data-room-count', '7');
  await expect(viewer).toHaveAttribute('data-furniture-count', '28');
  const metrics = await viewer.evaluate((element) => ({
    walls: Number(element.getAttribute('data-wall-count')),
    wallBoxes: Number(element.getAttribute('data-wall-box-count')),
    openings: Number(element.getAttribute('data-opening-count')),
    meshes: Number(element.getAttribute('data-mesh-count')),
    materials: Number(element.getAttribute('data-material-count')),
    geometries: Number(element.getAttribute('data-geometry-count')),
    textures: Number(element.getAttribute('data-texture-count')),
    triangles: Number(element.getAttribute('data-triangles')),
    drawCalls: Number(element.getAttribute('data-draw-calls')),
    memoryGeometries: Number(element.getAttribute('data-memory-geometries')),
    memoryTextures: Number(element.getAttribute('data-memory-textures')),
  }));
  expect(metrics.walls).toBeGreaterThan(0);
  expect(metrics.wallBoxes).toBeGreaterThan(metrics.walls);
  expect(metrics.openings).toBeGreaterThan(0);
  expect(metrics.meshes).toBeGreaterThan(28);
  expect(metrics.materials).toBeGreaterThan(0);
  expect(metrics.geometries).toBeGreaterThan(0);
  expect(metrics.textures).toBeGreaterThan(0);
  expect(metrics.triangles).toBeGreaterThan(0);
  expect(metrics.drawCalls).toBeGreaterThan(0);
  expect(metrics.memoryGeometries).toBeGreaterThan(0);
  expect(metrics.memoryTextures).toBeGreaterThan(0);

  await page.getByRole('button', { name: 'Sin paredes' }).click();
  await expect(viewer).toHaveAttribute('data-wall-mode', 'none');
  await page.getByRole('button', { name: 'Completo' }).click();
  await expect(viewer).toHaveAttribute('data-wall-mode', 'full');
  await page.getByRole('button', { name: 'Inteligente' }).click();
  await expect(viewer).toHaveAttribute('data-wall-mode', 'smart');

  const topView = page.getByRole('button', { name: 'Cenital' });
  await topView.click();
  await expect(topView).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: 'Isométrica' }).click();
  await page.getByRole('button', { name: 'Restablecer vista 3D' }).click();

  const audit = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze();
  expect(audit.violations).toEqual([]);

  await page.setViewportSize({ width: 768, height: 1024 });
  await page.waitForTimeout(500);
  await expect(page.locator('app-plan-3d canvas')).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(500);
  await expect(page.locator('app-plan-3d canvas')).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflow).toBe(false);

  await selector.getByRole('button', { name: '2D', exact: true }).click();
  await expect(page.locator('app-plan-canvas')).toBeVisible();
  await expect(page.locator('app-plan-3d')).toHaveCount(0);
  await expect(page.locator('.canvas-tools')).toBeVisible();

  for (let cycle = 0; cycle < 2; cycle += 1) {
    await selector.getByRole('button', { name: '3D', exact: true }).click();
    await expect(page.locator('app-plan-3d canvas')).toBeVisible({ timeout: 30_000 });
    await selector.getByRole('button', { name: '2D', exact: true }).click();
    await expect(page.locator('app-plan-3d')).toHaveCount(0);
  }
  await expect(page.locator('app-plan-canvas')).toBeVisible();
});

test('genera alternativas directamente desde 3D sin volver a 2D', async ({ page, request }) => {
  test.setTimeout(240_000);
  const seeded = await seedReferenceProject(request, '3D generación');
  await openSeededProject(page, seeded);
  await selectRooms(page, ['Dormitorio principal', 'Dormitorio secundario']);

  await page.getByRole('button', { name: '3D', exact: true }).click();
  await expect(page.locator('app-plan-3d canvas')).toBeVisible({ timeout: 30_000 });

  await openGeneration(page);
  await page.locator('input[value="swap"]').check();
  await setAlternatives(page, 1);
  await generate(page);
  await waitForAlternatives(page);
  await expect(page.locator('.alternative-card').first()).toBeVisible();
  await expect(page.locator('app-plan-3d')).toBeVisible();

  await page.getByRole('button', { name: 'Cerrar', exact: true }).click();
  await expect(page.locator('app-plan-3d canvas')).toBeVisible();
  await expect(page.locator('app-plan-canvas')).toBeHidden();
});

test('sincroniza las capas aplicables entre 2D y 3D', async ({ page, request }) => {
  const seeded = await seedReferenceProject(request, '3D capas');
  await openSeededProject(page, seeded);
  await page.locator('.layers-drawer summary').click();

  const wallLayer = page.locator('.layers label').filter({ hasText: 'Muros' }).locator('input');
  const openingsLayer = page
    .locator('.layers label')
    .filter({ hasText: 'Puertas y ventanas' })
    .locator('input');
  const furnitureLayer = page
    .locator('.layers label')
    .filter({ hasText: 'Mobiliario' })
    .locator('input');
  const gridLayer = page.getByRole('checkbox', { name: /^Rejilla/ });

  await page.getByRole('button', { name: '3D', exact: true }).click();
  const viewer = page.locator('.viewer3d');
  await expect(viewer).toHaveAttribute('data-layer-walls', 'true');
  await expect(gridLayer).toBeDisabled();

  await wallLayer.uncheck();
  await expect(viewer).toHaveAttribute('data-layer-walls', 'false');
  await expect(page.getByRole('button', { name: 'Inteligente' })).toBeDisabled();
  await wallLayer.check();
  await expect(page.getByRole('button', { name: 'Inteligente' })).toBeEnabled();

  await openingsLayer.uncheck();
  await expect(viewer).toHaveAttribute('data-layer-openings', 'false');
  await expect(viewer).toHaveAttribute('data-opening-count', '0');
  await openingsLayer.check();
  await expect
    .poll(async () => Number(await viewer.getAttribute('data-opening-count')))
    .toBeGreaterThan(0);

  await furnitureLayer.uncheck();
  await expect(viewer).toHaveAttribute('data-layer-furniture', 'false');
  await furnitureLayer.check();
  await expect(viewer).toHaveAttribute('data-layer-furniture', 'true');
});

test('la edición 3D sincroniza selección, arrastre, rotación, bloqueo y guardado', async ({
  page,
  request,
}) => {
  const seeded = await seedReferenceProject(request, '3D edición');
  await page.setViewportSize({ width: 1440, height: 900 });
  await openSeededProject(page, seeded);
  await page.getByRole('button', { name: '3D', exact: true }).click();
  const viewer = page.locator('.viewer3d');
  const canvas = page.locator('app-plan-3d canvas');
  await expect(canvas).toBeVisible({ timeout: 30_000 });
  await expect(viewer).toHaveAttribute('data-wall-mode', 'smart');
  const rebuildCount = await viewer.getAttribute('data-rebuild-count');

  const canvasBox = await canvas.boundingBox();
  if (canvasBox === null) {
    throw new Error('3D canvas has no bounding box');
  }
  let hit: { x: number; y: number } | null = null;
  for (const yRatio of [0.35, 0.45, 0.55, 0.65]) {
    for (const xRatio of [0.25, 0.35, 0.45, 0.55, 0.65]) {
      const x = canvasBox.x + canvasBox.width * xRatio;
      const y = canvasBox.y + canvasBox.height * yRatio;
      await page.mouse.click(x, y);
      await page.waitForTimeout(80);
      if ((await viewer.getAttribute('data-selected-furniture')) !== null) {
        hit = { x, y };
        break;
      }
    }
    if (hit !== null) {
      break;
    }
  }
  expect(hit).not.toBeNull();
  if (hit === null) {
    return;
  }

  await expect(page.locator('.inspector')).toBeVisible();
  const selectedId = await viewer.getAttribute('data-selected-furniture');
  expect(selectedId).toBeTruthy();
  const audit = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze();
  expect(audit.violations).toEqual([]);
  const lockButton = page.locator('.lock-button');
  if ((await lockButton.textContent())?.includes('Desbloquear')) {
    await lockButton.click();
    await expect(lockButton).toContainText('Bloquear mueble');
  }

  const before = await inspectorPosition(page);
  await page.mouse.move(hit.x, hit.y);
  await page.mouse.down();
  await page.mouse.move(hit.x + 70, hit.y + 30, { steps: 10 });
  await page.mouse.up();
  await page.waitForTimeout(150);
  const moved = await inspectorPosition(page);
  expect(moved).not.toEqual(before);
  await expect(viewer).toHaveAttribute('data-rebuild-count', rebuildCount ?? '1');
  const transforms = Number(await viewer.getAttribute('data-transform-update-count'));
  expect(transforms).toBeGreaterThan(1);

  await page.keyboard.press('Control+z');
  await expect.poll(() => inspectorPosition(page)).toEqual(before);
  await page.keyboard.press('Control+Shift+z');
  await expect.poll(() => inspectorPosition(page)).toEqual(moved);

  await page.getByRole('button', { name: 'Girar +90°' }).click();
  await expect(page.locator('.position-grid dd').nth(2)).toHaveText('90°');
  await page.keyboard.press('Control+z');
  await expect(page.locator('.position-grid dd').nth(2)).toHaveText('0°');
  await page.keyboard.press('Control+Shift+z');
  await expect(page.locator('.position-grid dd').nth(2)).toHaveText('90°');

  await lockButton.click();
  await expect(lockButton).toContainText('Desbloquear mueble');
  const lockedPosition = await inspectorPosition(page);
  await page.keyboard.press('ArrowRight');
  await expect.poll(() => inspectorPosition(page)).toEqual(lockedPosition);
  await page.getByRole('button', { name: 'Girar +90°' }).click();
  await expect(page.locator('.position-grid dd').nth(2)).toHaveText('90°');
  await lockButton.click();
  await expect(lockButton).toContainText('Bloquear mueble');

  await page.getByRole('button', { name: '2D', exact: true }).click();
  await expect(page.locator('app-plan-canvas')).toBeVisible();
  await expect(page.locator('.inspector')).toBeVisible();
  await expect.poll(() => inspectorPosition(page)).toEqual(lockedPosition);
  await expect(page.locator('.save-state[data-tone="dirty"]')).toBeVisible();
  await page.getByRole('button', { name: 'Guardar versión' }).click();
  await expect(page.locator('.version-badge')).toHaveText(/v2/);
  await expect(page.locator('.save-state[data-tone="dirty"]')).toHaveCount(0);
});

test('ofrece la alternativa 2D cuando WebGL no está disponible', async ({ page, request }) => {
  const seeded = await seedReferenceProject(request, '3D sin WebGL');
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext as unknown as (
      this: HTMLCanvasElement,
      contextId: string,
      ...args: unknown[]
    ) => RenderingContext | null;
    HTMLCanvasElement.prototype.getContext = function (
      this: HTMLCanvasElement,
      contextId: string,
      ...args: unknown[]
    ) {
      if (contextId === 'webgl' || contextId === 'webgl2' || contextId === 'experimental-webgl') {
        return null;
      }
      return original.call(this, contextId, ...args);
    } as typeof HTMLCanvasElement.prototype.getContext;
  });
  await openSeededProject(page, seeded);
  await page.getByRole('button', { name: '3D', exact: true }).click();
  await expect(page.locator('.viewer3d-fallback')).toBeVisible({ timeout: 30_000 });
  await expect(page.locator('.viewer3d-fallback')).toContainText('WebGL');
  await page.getByRole('button', { name: 'Volver a 2D' }).click();
  await expect(page.locator('app-plan-canvas')).toBeVisible();
  await expect(page.locator('app-plan-3d')).toHaveCount(0);
});

test.describe('3D móvil', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test('selecciona mobiliario con toque y muestra el inspector', async ({ page, request }) => {
    const seeded = await seedReferenceProject(request, '3D táctil');
    await openSeededProject(page, seeded);
    await page.getByRole('button', { name: '3D', exact: true }).click();
    const viewer = page.locator('.viewer3d');
    const canvas = page.locator('app-plan-3d canvas');
    await expect(canvas).toBeVisible({ timeout: 30_000 });
    const box = await canvas.boundingBox();
    if (box === null) {
      throw new Error('3D canvas has no bounding box');
    }
    for (const yRatio of [0.3, 0.4, 0.5, 0.6]) {
      for (const xRatio of [0.2, 0.3, 0.4, 0.5, 0.6, 0.7]) {
        await page.touchscreen.tap(box.x + box.width * xRatio, box.y + box.height * yRatio);
        await page.waitForTimeout(80);
        if ((await viewer.getAttribute('data-selected-furniture')) !== null) {
          await expect(page.locator('.inspector')).toBeVisible();
          const toolbarBox = await page.locator('.viewer3d-toolbar').boundingBox();
          const inspectorBox = await page.locator('.inspector').boundingBox();
          expect(toolbarBox).not.toBeNull();
          expect(inspectorBox).not.toBeNull();
          if (toolbarBox !== null && inspectorBox !== null) {
            expect(toolbarBox.y + toolbarBox.height).toBeLessThanOrEqual(inspectorBox.y + 1);
          }
          return;
        }
      }
    }
    throw new Error('No se pudo seleccionar mobiliario con toque');
  });
});

async function inspectorPosition(page: Page): Promise<number[]> {
  const texts = await page.locator('.position-grid dd').allTextContents();
  return texts.slice(0, 2).map((text) => Number(text.replace(/\D/g, '')));
}
