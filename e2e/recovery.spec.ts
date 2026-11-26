import { expect, test } from '@playwright/test';

import {
  generate,
  jobState,
  openGeneration,
  openSeededProject,
  seedReferenceProject,
  selectRooms,
  setAlternatives,
  waitForAlternatives,
} from './support/flow';

test('cancelación de job desde la UI con estado controlado', async ({ page, request }) => {
  const seeded = await seedReferenceProject(request, 'P7 E2E cancelación');
  await openSeededProject(page, seeded);
  await selectRooms(page, ['Dormitorio principal', 'Dormitorio secundario']);
  await openGeneration(page);

  const createResponse = {
    jobId: 'e2e-job',
    redistributionId: 'e2e-redistribution',
    status: 'queued',
    pollAfterMs: 100,
  };
  const running = jobState({
    id: 'e2e-redistribution',
    jobId: 'e2e-job',
    planVersionId: seeded.versionId,
    status: 'running',
    progress: 55,
    mode: 'swap',
    roomIds: ['room_bed_1', 'room_bed_2'],
  });
  const cancelled = jobState({
    id: 'e2e-redistribution',
    jobId: 'e2e-job',
    planVersionId: seeded.versionId,
    status: 'cancelled',
    progress: 100,
    mode: 'swap',
    roomIds: ['room_bed_1', 'room_bed_2'],
    errorCode: 'CANCELLED',
    errorDetail: { code: 'CANCELLED', message: 'cancelada por E2E' },
  });

  await page.route('**/api/v1/redistributions**', async (route) => {
    const requestUrl = new URL(route.request().url());
    const method = route.request().method();
    if (method === 'POST' && requestUrl.pathname.endsWith('/redistributions')) {
      await route.fulfill({
        status: 202,
        contentType: 'application/json',
        body: JSON.stringify(createResponse),
      });
      return;
    }
    if (requestUrl.pathname.endsWith('/cancel')) {
      await route.fulfill({
        status: 202,
        contentType: 'application/json',
        body: JSON.stringify(cancelled),
      });
      return;
    }
    if (requestUrl.pathname.endsWith('/e2e-redistribution')) {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(running),
      });
      return;
    }
    await route.continue();
  });

  await page.locator('input[value="swap"]').check();
  await generate(page);
  await expect(page.getByRole('button', { name: 'Cancelar generación' })).toBeVisible();
  await page.getByRole('button', { name: 'Cancelar generación' }).click();

  await expect(page.getByText('Generación cancelada')).toBeVisible();
  await expect(page.getByRole('dialog')).toBeVisible();
});

test('recuperación tras pérdida de conexión durante el polling', async ({ page, request }) => {
  test.setTimeout(240_000);
  const seeded = await seedReferenceProject(request, 'P7 E2E reconexión');
  await openSeededProject(page, seeded);
  await selectRooms(page, ['Dormitorio principal', 'Dormitorio secundario']);
  await openGeneration(page);
  await setAlternatives(page, 1);

  await page.route('**/api/v1/redistributions/*', async (route) => {
    const requestUrl = new URL(route.request().url());
    if (
      route.request().method() === 'GET' &&
      /^\/api\/v1\/redistributions\/[^/]+$/.test(requestUrl.pathname)
    ) {
      await route.abort('failed');
      return;
    }
    await route.continue();
  });

  await generate(page);
  const retry = page.getByRole('button', { name: 'Reintentar conexión' });
  await expect(retry).toBeVisible({ timeout: 20_000 });

  await page.unroute('**/api/v1/redistributions/*');
  await retry.click();
  await waitForAlternatives(page);
  await page.getByRole('button', { name: 'Cerrar', exact: true }).click();
});
