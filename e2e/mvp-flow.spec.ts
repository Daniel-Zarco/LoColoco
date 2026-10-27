import { expect, test } from '@playwright/test';

import {
  acceptFirstAlternative,
  generate,
  openGeneration,
  openSeededProject,
  seedReferenceProject,
  selectRooms,
  setAlternatives,
  toggleLockAndSave,
  waitForAlternatives,
} from './support/flow';

test('flujo MVP: cargar, editar, guardar, redistribuir, comparar y aceptar', async ({
  page,
  request,
}) => {
  test.setTimeout(240_000);
  const seeded = await seedReferenceProject(request, 'P7 E2E flujo');
  await openSeededProject(page, seeded);

  await toggleLockAndSave(page);
  await expect(page.locator('.editor-notice')).toContainText('Versión v2');

  await selectRooms(page, ['Dormitorio 2', 'Dormitorio 3']);
  await openGeneration(page);
  await page.locator('input[value="swap"]').check();
  await setAlternatives(page, 2);
  await generate(page);
  await waitForAlternatives(page);

  const alternatives = page.locator('.alternative-card');
  expect(await alternatives.count()).toBeGreaterThan(0);
  expect(await alternatives.count()).toBeLessThanOrEqual(2);
  await expect(page.locator('.score').first()).toBeVisible();
  await expect(page.locator('.score-panel')).toBeVisible();
  await expect(page.locator('.diff-panel')).toBeVisible();

  await acceptFirstAlternative(page, 3);

  const versionsResponse = await request.get(`/api/v1/plans/${seeded.planId}/versions`);
  expect(versionsResponse.ok()).toBeTruthy();
  const versions = (await versionsResponse.json()) as Array<{ versionNo: number }>;
  expect(versions.map((version) => version.versionNo)).toEqual([1, 2, 3]);

  const planResponse = await request.get(`/api/v1/plans/${seeded.planId}`);
  const detail = (await planResponse.json()) as { headVersion: { versionNo: number } };
  expect(detail.headVersion.versionNo).toBe(3);
});
