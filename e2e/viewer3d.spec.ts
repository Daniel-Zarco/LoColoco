import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { openSeededProject, seedReferenceProject } from './support/flow';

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

  const viewer = page.locator('.viewer3d');
  await expect(viewer).toHaveAttribute('data-wall-mode', 'smart');
  await expect(viewer).toHaveAttribute('data-room-count', '8');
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
