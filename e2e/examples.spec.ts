import { expect, test } from '@playwright/test';

import {
  generate,
  openGeneration,
  openSeededProject,
  seedReferenceProject,
  selectFurniture,
  selectPlanByName,
  selectRooms,
  setAlternatives,
  waitForAlternatives,
} from './support/flow';

test('alterna entre las dos viviendas de ejemplo y opera el optimizador', async ({
  page,
  request,
}) => {
  test.setTimeout(240_000);
  const seeded = await seedReferenceProject(request, 'Ejemplos E2E');
  await openSeededProject(page, seeded);

  const planSelect = page.locator('.plan-field select');
  await expect(planSelect.locator('option')).toHaveCount(2);
  const planNames = (await planSelect.locator('option').allTextContents()).map((name) =>
    name.trim(),
  );
  expect(planNames).toContain('Vivienda clásica');
  expect(planNames).toContain('Vivienda moderna');
  await expect(planSelect).toHaveValue(seeded.planId);

  await page.getByRole('button', { name: '3D', exact: true }).click();
  await expect(page.locator('.viewer3d')).toHaveAttribute('data-room-count', '7');
  await expect(page.locator('.viewer3d')).toHaveAttribute('data-furniture-count', '28');
  await page.getByRole('button', { name: '2D', exact: true }).click();

  await selectPlanByName(page, 'Vivienda moderna');
  await expect(planSelect).toHaveValue(seeded.modernPlanId);
  await expect(page.locator('.room-card')).toHaveCount(7);
  await expect(page.locator('.version-badge')).toHaveText(/v1/);

  await page.getByRole('button', { name: '3D', exact: true }).click();
  const viewer = page.locator('.viewer3d');
  await expect(viewer).toHaveAttribute('data-room-count', '7');
  await expect(viewer).toHaveAttribute('data-furniture-count', '34');

  await planSelect.selectOption(seeded.planId);
  await expect(viewer).toHaveAttribute('data-furniture-count', '28');
  await planSelect.selectOption(seeded.modernPlanId);
  await expect(viewer).toHaveAttribute('data-furniture-count', '34');
  await page.getByRole('button', { name: '2D', exact: true }).click();

  await selectFurniture(page);
  await page.getByRole('button', { name: 'Girar +90°' }).click();
  await expect(page.locator('.save-state[data-tone="dirty"]')).toBeVisible();

  page.once('dialog', (dialog) => dialog.dismiss());
  await planSelect.selectOption(seeded.planId);
  await expect(planSelect).toHaveValue(seeded.modernPlanId);
  await expect(page.locator('.save-state[data-tone="dirty"]')).toBeVisible();

  page.once('dialog', (dialog) => dialog.accept());
  await planSelect.selectOption(seeded.planId);
  await expect(planSelect).toHaveValue(seeded.planId);
  await expect(page.locator('.save-state[data-tone="dirty"]')).toHaveCount(0);

  await selectPlanByName(page, 'Vivienda moderna');
  await expect(planSelect).toHaveValue(seeded.modernPlanId);

  await page.locator('.room-card').filter({ hasText: 'Dormitorio secundario 1' }).click();
  await openGeneration(page);
  await page.locator('input[value="redistribute"]').check();
  await setAlternatives(page, 1);
  await generate(page);
  await waitForAlternatives(page);
  expect(await page.locator('.alternative-card').count()).toBeGreaterThan(0);
  await page.getByRole('button', { name: 'Cerrar', exact: true }).click();

  const clearSelection = page.getByRole('button', { name: 'Limpiar selección' });
  if (await clearSelection.isVisible()) {
    await clearSelection.click();
  }
  await selectRooms(page, ['Dormitorio secundario 1', 'Dormitorio secundario 2']);
  await openGeneration(page);
  await page.locator('input[value="swap"]').check();
  await setAlternatives(page, 1);
  await generate(page);
  await waitForAlternatives(page);
  expect(await page.locator('.alternative-card').count()).toBeGreaterThan(0);
  await page.getByRole('button', { name: 'Cerrar', exact: true }).click();

  await selectPlanByName(page, 'Vivienda clásica');
  await expect(planSelect).toHaveValue(seeded.planId);
  await selectRooms(page, ['Salón-comedor', 'Cocina']);
  await openGeneration(page);
  await expect(page.locator('.alternative-card')).toHaveCount(0);
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click();
});
