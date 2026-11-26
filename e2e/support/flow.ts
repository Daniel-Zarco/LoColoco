import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { expect, type APIRequestContext, type Page } from '@playwright/test';

export interface SeededProject {
  projectId: string;
  planId: string;
  versionId: string;
  planName: string;
  modernPlanId: string;
  modernVersionId: string;
}

export interface JobStateOptions {
  id: string;
  jobId: string;
  planVersionId: string;
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';
  progress?: number;
  mode?: 'redistribute' | 'swap';
  roomIds?: string[];
  resultStatus?: 'complete' | 'partial' | 'infeasible' | null;
  errorCode?: string | null;
  errorDetail?: Record<string, unknown> | null;
}

const REFERENCE_PLAN = resolve(__dirname, '../../data/examples/apartment_8_rooms_reference.json');
const MODERN_PLAN = resolve(__dirname, '../../data/examples/casa_moderna_3_dormitorios.json');

export function referencePlan(): Record<string, unknown> {
  return JSON.parse(readFileSync(REFERENCE_PLAN, 'utf-8')) as Record<string, unknown>;
}

export function modernPlan(): Record<string, unknown> {
  return JSON.parse(readFileSync(MODERN_PLAN, 'utf-8')) as Record<string, unknown>;
}

export async function seedReferenceProject(
  request: APIRequestContext,
  label: string,
): Promise<SeededProject> {
  const projectResponse = await request.post('/api/v1/projects', {
    data: { name: `${label} ${Date.now()}-${Math.random().toString(16).slice(2, 8)}` },
  });
  expect(projectResponse.ok()).toBeTruthy();
  const project = (await projectResponse.json()) as { id: string };

  const modernImportResponse = await request.post(`/api/v1/projects/${project.id}/plans/import`, {
    data: modernPlan(),
  });
  expect(modernImportResponse.ok()).toBeTruthy();
  const modernImported = (await modernImportResponse.json()) as {
    plan: { id: string; name: string };
    version: { id: string };
  };

  const importResponse = await request.post(`/api/v1/projects/${project.id}/plans/import`, {
    data: referencePlan(),
  });
  expect(importResponse.ok()).toBeTruthy();
  const imported = (await importResponse.json()) as {
    plan: { id: string; name: string };
    version: { id: string };
  };

  return {
    projectId: project.id,
    planId: imported.plan.id,
    versionId: imported.version.id,
    planName: imported.plan.name,
    modernPlanId: modernImported.plan.id,
    modernVersionId: modernImported.version.id,
  };
}

export async function openSeededProject(page: Page, seeded: SeededProject): Promise<void> {
  await page.goto('/');
  await expect(page.locator('app-plan-editor')).toBeVisible();
  await page.locator('.workspace-bar select').first().selectOption(seeded.projectId);
  await expect(page.locator('.version-badge')).toHaveText(/v1/);
  await expect(page.locator('.connection-badge')).toHaveAttribute(
    'aria-label',
    'Conexión con la API activa',
  );
}

export async function selectPlanByName(page: Page, name: string): Promise<void> {
  const select = page.locator('.plan-field select');
  const value = await select.locator('option').filter({ hasText: name }).getAttribute('value');
  if (value === null) {
    throw new Error(`No se encontró el plano ${name}`);
  }
  await select.selectOption(value);
  await expect(select).toHaveValue(value);
}

export async function selectFurniture(page: Page): Promise<void> {
  const furniture = page.locator('.furniture:not(.locked)').first();
  await furniture.focus();
  await furniture.press('Enter');
  await expect(page.locator('.lock-button')).toBeVisible();
}

export async function toggleLockAndSave(page: Page): Promise<void> {
  await selectFurniture(page);
  await page.locator('.lock-button').click();
  await expect(page.locator('.save-state[data-tone="dirty"]')).toBeVisible();
  await page.getByRole('button', { name: 'Guardar versión' }).click();
  await expect(page.locator('.version-badge')).toHaveText(/v2/);
  await expect(page.locator('.save-state[data-tone="dirty"]')).toHaveCount(0);
}

export async function selectRooms(page: Page, names: string[]): Promise<void> {
  for (const name of names) {
    await page.locator('.room-card').filter({ hasText: name }).click();
  }
  await expect(page.locator('.selection-status')).toContainText(
    `${names.length} de 2 espacios seleccionados`,
  );
}

export async function openGeneration(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Optimizar distribución' }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
}

export async function setAlternatives(page: Page, count: number): Promise<void> {
  const input = page.locator('.optimization-dialog input[type="number"]').first();
  await input.fill(String(count));
  await input.dispatchEvent('change');
}

export async function generate(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Generar con worker' }).click();
}

export async function waitForAlternatives(page: Page): Promise<void> {
  await expect(page.locator('.alternative-card').first()).toBeVisible({ timeout: 180_000 });
  await expect(page.locator('.comparison-grid app-plan-preview')).toHaveCount(2);
  await expect(page.locator('.diff-panel')).toBeVisible();
}

export async function acceptFirstAlternative(page: Page, expectedVersion: number): Promise<void> {
  await page.getByRole('button', { name: 'Aceptar como nueva versión' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.locator('.version-badge')).toHaveText(new RegExp(`v${expectedVersion}`));
}

export function jobState(options: JobStateOptions): Record<string, unknown> {
  const now = new Date().toISOString();
  return {
    id: options.id,
    jobId: options.jobId,
    planVersionId: options.planVersionId,
    mode: options.mode ?? 'redistribute',
    roomIds: options.roomIds ?? ['room_living'],
    lockedFurnitureIds: [],
    options: {
      alternatives: 2,
      profile: 'balanced',
      allowRotationDeg: [0, 90, 180, 270],
      minAisleMm: 600,
      doorClearanceMm: 800,
      minDiversityMm: 300,
      keepItemsInRoom: (options.mode ?? 'redistribute') === 'redistribute',
      preserveRoomFunction: true,
      maxSolveSeconds: 30,
      seed: 42,
    },
    status: options.status,
    progress: options.progress ?? (options.status === 'running' ? 50 : 0),
    attempts: 1,
    resultStatus: options.resultStatus ?? null,
    errorCode: options.errorCode ?? null,
    errorDetail: options.errorDetail ?? null,
    lastError: null,
    createdAt: now,
    startedAt: options.status === 'queued' ? null : now,
    finishedAt: ['succeeded', 'failed', 'cancelled'].includes(options.status) ? now : null,
    updatedAt: now,
  };
}
