import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

import {
  openGeneration,
  openSeededProject,
  seedReferenceProject,
  selectFurniture,
  selectRooms,
} from './support/flow';

test('un conflicto 409 conserva cambios y permite recargar la cabeza', async ({
  page,
  request,
}) => {
  const seeded = await seedReferenceProject(request, 'P7 E2E conflicto');
  await openSeededProject(page, seeded);

  const documentResponse = await request.get(`/api/v1/plan-versions/${seeded.versionId}`);
  expect(documentResponse.ok()).toBeTruthy();
  const document = (await documentResponse.json()) as {
    furniture: Array<{ locked: boolean }>;
  };
  const changed = structuredClone(document);
  changed.furniture[0]!.locked = true;
  const conflictVersion = await request.post(`/api/v1/plans/${seeded.planId}/versions`, {
    data: {
      baseVersionId: seeded.versionId,
      plan: changed,
      note: 'Versión concurrente E2E',
    },
  });
  expect(conflictVersion.status()).toBe(201);

  await selectFurniture(page);
  await page.locator('.lock-button').click();
  await expect(page.locator('.save-state[data-tone="dirty"]')).toBeVisible();
  await page.getByRole('button', { name: 'Guardar versión' }).click();

  const alert = page.getByRole('alert').filter({ hasText: 'CONFLICT' });
  await expect(alert).toBeVisible();
  await expect(alert).toContainText('Recargar cabeza');
  await expect(page.locator('.save-state[data-tone="dirty"]')).toBeVisible();

  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Recargar cabeza' }).click();
  await expect(page.locator('.version-badge')).toHaveText(/v2/);
  await expect(page.locator('.save-state[data-tone="dirty"]')).toHaveCount(0);
  await expect(alert).toHaveCount(0);
});

test('la navegación entre proyectos respeta el descarte de cambios locales', async ({
  page,
  request,
}) => {
  const first = await seedReferenceProject(request, 'P7 E2E proyecto A');
  const second = await seedReferenceProject(request, 'P7 E2E proyecto B');
  await openSeededProject(page, second);

  await selectFurniture(page);
  await page.locator('.lock-button').click();
  await expect(page.locator('.save-state[data-tone="dirty"]')).toBeVisible();

  const projectSelect = page.locator('.workspace-bar select').first();
  page.once('dialog', (dialog) => dialog.dismiss());
  await projectSelect.selectOption(first.projectId);
  await expect(projectSelect).toHaveValue(second.projectId);
  await expect(page.locator('.save-state[data-tone="dirty"]')).toBeVisible();

  page.once('dialog', (dialog) => dialog.accept());
  await projectSelect.selectOption(first.projectId);
  await expect(projectSelect).toHaveValue(first.projectId);
  await expect(page.locator('.save-state[data-tone="dirty"]')).toHaveCount(0);
});

test('muestra la vista previa local mientras bootstrap consulta la API', async ({ page, request }) => {
  await seedReferenceProject(request, 'P7 E2E carga');
  await page.route('**/api/v1/projects', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 900));
    await route.continue();
  });

  await page.goto('/');

  await expect(page.locator('app-plan-editor')).toBeVisible();
  await expect(page.locator('.loading-card')).toHaveCount(0);
  await expect(page.locator('.readonly-badge')).toBeVisible();
  await expect(page.locator('.connection-badge')).toHaveAttribute('data-tone', 'demo');
  await expect(page.locator('.save-action')).toHaveCount(0);

  await expect(page.locator('.connection-badge')).toHaveAttribute('data-tone', 'online', {
    timeout: 15_000,
  });
  await expect(page.locator('.save-action')).toBeVisible();
});

test('mantiene responsive, teclado y sin overflow en móvil', async ({ page, request }) => {
  const seeded = await seedReferenceProject(request, 'P7 E2E móvil');
  await page.setViewportSize({ width: 390, height: 844 });
  await openSeededProject(page, seeded);

  const openSpaces = page.getByRole('button', { name: /abrir panel de espacios/i });
  if (await openSpaces.isVisible()) {
    await openSpaces.click();
    await expect(page.locator('.panel-close')).toBeFocused();
  }
  const firstRoom = page.locator('.room-card').first();
  await firstRoom.focus();
  await firstRoom.press('Enter');
  await expect(firstRoom).toHaveAttribute('aria-pressed', 'true');

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflow).toBe(false);
});

test('el ajuste inicial mantiene plano y etiquetas dentro del área segura', async ({
  page,
  request,
}) => {
  const seeded = await seedReferenceProject(request, 'P7 E2E área segura');
  await page.setViewportSize({ width: 1440, height: 900 });
  await openSeededProject(page, seeded);

  for (const viewport of [
    { width: 1440, height: 900 },
    { width: 768, height: 1024 },
    { width: 390, height: 844 },
  ]) {
    await page.setViewportSize(viewport);
    await page.waitForTimeout(600);
    const safety = await canvasSafety(page);
    expect(safety.labelFurniture).toEqual([]);
    expect(safety.labelLabels).toEqual([]);
    expect(safety.outsideCanvas).toEqual([]);
    expect(safety.underToolbar).toEqual([]);
    expect(safety.underDock).toEqual([]);
  }

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.waitForTimeout(600);
  await selectFurniture(page);
  await page.waitForTimeout(600);
  const desktopInspector = await canvasSafety(page);
  expect(desktopInspector.labelFurniture).toEqual([]);
  expect(desktopInspector.outsideCanvas).toEqual([]);
  expect(desktopInspector.underToolbar).toEqual([]);
  expect(desktopInspector.underInspector).toEqual([]);

  await page.setViewportSize({ width: 768, height: 1024 });
  await page.waitForTimeout(700);
  const tabletInspector = await canvasSafety(page);
  expect(tabletInspector.outsideCanvas).toEqual([]);
  expect(tabletInspector.underToolbar).toEqual([]);
  expect(tabletInspector.underInspector).toEqual([]);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(700);
  const mobileInspector = await canvasSafety(page);
  expect(mobileInspector.outsideCanvas).toEqual([]);
});

test('cabeceras de seguridad y CORS local básicos', async ({ request }) => {
  const home = await request.get('/');
  expect(home.ok()).toBeTruthy();
  expect(home.headers()['x-content-type-options']).toBe('nosniff');
  expect(home.headers()['x-frame-options']).toBe('DENY');
  expect(home.headers()['referrer-policy']).toBe('no-referrer');

  const crossOrigin = await request.fetch('/api/v1/meta', {
    headers: { Origin: 'https://evil.example' },
  });
  expect(crossOrigin.ok()).toBeTruthy();
  expect(crossOrigin.headers()['access-control-allow-origin']).toBeUndefined();
});

test('editor y diálogo no tienen violaciones axe WCAG A/AA', async ({ page, request }) => {
  const seeded = await seedReferenceProject(request, 'P7 E2E a11y');
  await openSeededProject(page, seeded);

  const editorAudit = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze();
  expect(editorAudit.violations).toEqual([]);

  await selectRooms(page, ['Dormitorio principal', 'Dormitorio secundario']);
  await openGeneration(page);
  const dialogAudit = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze();
  expect(dialogAudit.violations).toEqual([]);
});

async function canvasSafety(page: Page): Promise<{
  labelFurniture: string[];
  labelLabels: string[];
  outsideCanvas: string[];
  underToolbar: string[];
  underDock: string[];
  underInspector: string[];
}> {
  return page.evaluate(() => {
    const box = (element: Element): DOMRect => element.getBoundingClientRect();
    const intersects = (first: DOMRect, second: DOMRect): boolean =>
      Math.min(first.right, second.right) - Math.max(first.left, second.left) > 1 &&
      Math.min(first.bottom, second.bottom) - Math.max(first.top, second.top) > 1;
    const canvas = box(document.querySelector('.canvas-shell')!);
    const toolbar = box(document.querySelector('.canvas-tools')!);
    const inspector = document.querySelector('.inspector');
    const inspectorBox = inspector === null ? null : box(inspector);
    const dock = document.querySelector('.dock-reason');
    const dockBox = dock === null ? null : box(dock);
    const labels = [...document.querySelectorAll('.room-label-group')].map((element) => ({
      name: element.textContent?.trim().replace(/\s+/g, ' ') ?? '',
      box: box(element),
    }));
    const furniture = [...document.querySelectorAll('.furniture')].map((element) => ({
      name: element.querySelector('text')?.textContent?.trim() ?? 'mueble',
      box: box(element),
    }));
    const labelFurniture: string[] = [];
    const labelLabels: string[] = [];
    for (let index = 0; index < labels.length; index += 1) {
      for (const item of furniture) {
        if (intersects(labels[index]!.box, item.box)) {
          labelFurniture.push(`${labels[index]!.name} / ${item.name}`);
        }
      }
      for (let next = index + 1; next < labels.length; next += 1) {
        if (intersects(labels[index]!.box, labels[next]!.box)) {
          labelLabels.push(`${labels[index]!.name} / ${labels[next]!.name}`);
        }
      }
    }
    const planItems = [...labels, ...furniture];
    return {
      labelFurniture,
      labelLabels,
      outsideCanvas: planItems
        .filter(
          (item) =>
            item.box.left < canvas.left - 1 ||
            item.box.top < canvas.top - 1 ||
            item.box.right > canvas.right + 1 ||
            item.box.bottom > canvas.bottom + 1,
        )
        .map((item) => item.name),
      underToolbar: planItems
        .filter((item) => intersects(item.box, toolbar))
        .map((item) => item.name),
      underDock:
        dockBox === null
          ? []
          : planItems.filter((item) => intersects(item.box, dockBox)).map((item) => item.name),
      underInspector:
        inspectorBox === null
          ? []
          : planItems.filter((item) => intersects(item.box, inspectorBox)).map((item) => item.name),
    };
  });
}
