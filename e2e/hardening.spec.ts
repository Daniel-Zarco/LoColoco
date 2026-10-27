import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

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
  await expect(page.locator('.changes-badge')).toBeVisible();
  await page.getByRole('button', { name: 'Guardar versión' }).click();

  const alert = page.getByRole('alert').filter({ hasText: 'CONFLICT' });
  await expect(alert).toBeVisible();
  await expect(alert).toContainText('Recargar cabeza');
  await expect(page.locator('.changes-badge')).toBeVisible();

  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Recargar cabeza' }).click();
  await expect(page.locator('.version-badge')).toHaveText(/v2/);
  await expect(page.locator('.changes-badge')).toHaveCount(0);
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
  await expect(page.locator('.changes-badge')).toBeVisible();

  const projectSelect = page.locator('.workspace-bar select').first();
  page.once('dialog', (dialog) => dialog.dismiss());
  await projectSelect.selectOption(first.projectId);
  await expect(projectSelect).toHaveValue(second.projectId);
  await expect(page.locator('.changes-badge')).toBeVisible();

  page.once('dialog', (dialog) => dialog.accept());
  await projectSelect.selectOption(first.projectId);
  await expect(projectSelect).toHaveValue(first.projectId);
  await expect(page.locator('.changes-badge')).toHaveCount(0);
});

test('muestra el estado de carga mientras bootstrap consulta la API', async ({ page, request }) => {
  await seedReferenceProject(request, 'P7 E2E carga');
  await page.route('**/api/v1/projects', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 900));
    await route.continue();
  });

  await page.goto('/');

  await expect(page.locator('.loading-card')).toBeVisible();
  await expect(page.locator('app-plan-editor')).toBeVisible();
});

test('mantiene responsive, teclado y sin overflow en móvil', async ({ page, request }) => {
  const seeded = await seedReferenceProject(request, 'P7 E2E móvil');
  await page.setViewportSize({ width: 390, height: 844 });
  await openSeededProject(page, seeded);

  const firstRoom = page.locator('.room-card').first();
  await firstRoom.focus();
  await firstRoom.press('Enter');
  await expect(firstRoom).toHaveAttribute('aria-pressed', 'true');

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflow).toBe(false);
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

  await selectRooms(page, ['Dormitorio 2', 'Dormitorio 3']);
  await openGeneration(page);
  const dialogAudit = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze();
  expect(dialogAudit.violations).toEqual([]);
});
