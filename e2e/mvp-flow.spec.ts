import AxeBuilder from '@axe-core/playwright';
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

interface SnapshotFurniture {
  id: string;
  catalogId: string;
  roomId: string;
  label: string;
  heightMm: number;
  locked: boolean;
  pose: {
    centerMm: [number, number];
    widthMm: number;
    depthMm: number;
    rotationDeg: number;
  };
}

interface PlanSnapshot {
  furniture: SnapshotFurniture[];
}

interface AlternativeResponse {
  validation: { valid: boolean; hard_violations: unknown[] };
  proposedSnapshot: PlanSnapshot;
  moves: Array<{
    furnitureId: string;
    moveType: string;
    fromRoomId: string;
    toRoomId: string;
  }>;
}

test('flujo MVP: cargar, editar, guardar, intercambiar, comparar y aceptar', async ({
  page,
  request,
}) => {
  test.setTimeout(240_000);
  const seeded = await seedReferenceProject(request, 'P7 E2E flujo');
  await openSeededProject(page, seeded);

  await toggleLockAndSave(page);
  await expect(page.locator('.editor-notice')).toContainText('Versión v2');

  await selectRooms(page, ['Dormitorio principal', 'Dormitorio secundario']);
  await openGeneration(page);
  await page.locator('input[value="swap"]').check();
  await setAlternatives(page, 2);

  const versionsResponse = await request.get(`/api/v1/plans/${seeded.planId}/versions`);
  expect(versionsResponse.ok()).toBeTruthy();
  const versionList = (await versionsResponse.json()) as Array<{ id: string; versionNo: number }>;
  const baseVersion = versionList.find((version) => version.versionNo === 2);
  expect(baseVersion).toBeTruthy();
  const baseDocumentResponse = await request.get(`/api/v1/plan-versions/${baseVersion?.id}`);
  expect(baseDocumentResponse.ok()).toBeTruthy();
  const original = (await baseDocumentResponse.json()) as PlanSnapshot;

  const alternativesResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === 'GET' &&
      /\/redistributions\/[^/]+\/alternatives$/.test(new URL(response.url()).pathname),
  );
  await generate(page);
  await waitForAlternatives(page);
  const generatedAlternatives = (await (
    await alternativesResponsePromise
  ).json()) as AlternativeResponse[];
  expect(generatedAlternatives.length).toBeGreaterThan(0);
  for (const alternative of generatedAlternatives) {
    expect(alternative.validation.valid).toBe(true);
    expect(alternative.validation.hard_violations).toEqual([]);
    expectCompleteSwapSnapshot(original, alternative.proposedSnapshot);
    expectCompleteSwapMoves(original, alternative);
  }

  const alternatives = page.locator('.alternative-card');
  expect(await alternatives.count()).toBeGreaterThan(0);
  expect(await alternatives.count()).toBeLessThanOrEqual(2);
  await expect(page.locator('.score').first()).toBeVisible();
  await expect(page.locator('.score-panel')).toBeVisible();
  await expect(page.locator('.diff-panel')).toBeVisible();
  await expect(page.locator('.comparison-grid')).toBeVisible();
  await expect(page.locator('.comparison-tabs')).toHaveCount(0);

  const alternativeCount = await alternatives.count();
  await page.locator('.comparison-mode').getByRole('button', { name: '3D', exact: true }).click();
  const comparisonViewer = page.locator('.comparison-3d .viewer3d');
  await expect(comparisonViewer.locator('canvas')).toBeVisible({ timeout: 30_000 });
  await expect(comparisonViewer).toHaveAttribute('data-read-only-view', 'true');
  expect(Number(await comparisonViewer.getAttribute('data-highlight-count'))).toBeGreaterThan(0);
  const comparisonTabs = page.locator('.comparison-tabs button');
  await expect(comparisonTabs).toHaveCount(alternativeCount + 1);
  await expect(page.locator('.comparison-tabs button.active')).toContainText('#1');
  const comparisonAudit = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze();
  expect(comparisonAudit.violations).toEqual([]);

  await expect.poll(() => comparisonViewer.getAttribute('data-rebuild-count')).not.toBeNull();
  const rebuildCount = await comparisonViewer.getAttribute('data-rebuild-count');
  const transformsBefore = Number(
    await comparisonViewer.getAttribute('data-transform-update-count'),
  );
  await page.getByRole('button', { name: 'Plano original' }).click();
  await expect
    .poll(async () => Number(await comparisonViewer.getAttribute('data-transform-update-count')))
    .toBeGreaterThan(transformsBefore);
  await expect(comparisonViewer).toHaveAttribute('data-rebuild-count', rebuildCount ?? '1');
  await expect.poll(() => comparisonViewer.getAttribute('data-selected-furniture')).toBeNull();

  await page.locator('.comparison-mode').getByRole('button', { name: '2D', exact: true }).click();
  await expect(page.locator('.comparison-grid')).toBeVisible();
  await expect(page.locator('.comparison-tabs')).toHaveCount(0);

  await acceptFirstAlternative(page, 3);

  const versionsAfterAcceptResponse = await request.get(`/api/v1/plans/${seeded.planId}/versions`);
  expect(versionsAfterAcceptResponse.ok()).toBeTruthy();
  const versionsAfterAccept = (await versionsAfterAcceptResponse.json()) as Array<{
    versionNo: number;
  }>;
  expect(versionsAfterAccept.map((version) => version.versionNo)).toEqual([1, 2, 3]);

  const planResponse = await request.get(`/api/v1/plans/${seeded.planId}`);
  const detail = (await planResponse.json()) as {
    headVersion: { id: string; versionNo: number };
  };
  expect(detail.headVersion.versionNo).toBe(3);

  const acceptedDocumentResponse = await request.get(
    `/api/v1/plan-versions/${detail.headVersion.id}`,
  );
  expect(acceptedDocumentResponse.ok()).toBeTruthy();
  const accepted = (await acceptedDocumentResponse.json()) as PlanSnapshot;
  expectCompleteSwapSnapshot(original, accepted);
  const acceptedById = new Map(accepted.furniture.map((item) => [item.id, item]));
  for (const expected of generatedAlternatives[0].proposedSnapshot.furniture) {
    const actual = acceptedById.get(expected.id);
    expect(actual?.roomId).toBe(expected.roomId);
    expect(actual?.catalogId).toBe(expected.catalogId);
    expect(actual?.pose).toEqual(expected.pose);
  }
});

function expectCompleteSwapSnapshot(original: PlanSnapshot, proposed: PlanSnapshot): void {
  const destinations: Record<string, string> = {
    room_bed_1: 'room_bed_2',
    room_bed_2: 'room_bed_1',
  };
  const originalById = new Map(original.furniture.map((item) => [item.id, item]));
  const proposedById = new Map(proposed.furniture.map((item) => [item.id, item]));
  expect(proposedById.size).toBe(originalById.size);

  for (const [itemId, before] of originalById) {
    const after = proposedById.get(itemId);
    expect(after).toBeTruthy();
    if (after === undefined) {
      continue;
    }
    expect(after.id).toBe(before.id);
    expect(after.catalogId).toBe(before.catalogId);
    expect(after.label).toBe(before.label);
    expect(after.pose.widthMm).toBe(before.pose.widthMm);
    expect(after.pose.depthMm).toBe(before.pose.depthMm);
    expect(after.heightMm).toBe(before.heightMm);
    expect(after.locked).toBe(before.locked);

    if (before.locked) {
      expect(after.roomId).toBe(before.roomId);
      expect(after.pose).toEqual(before.pose);
    } else if (destinations[before.roomId] !== undefined) {
      expect(after.roomId).toBe(destinations[before.roomId]);
    } else {
      expect(after.roomId).toBe(before.roomId);
      expect(after.pose).toEqual(before.pose);
    }
  }
}

function expectCompleteSwapMoves(original: PlanSnapshot, alternative: AlternativeResponse): void {
  const destinations: Record<string, string> = {
    room_bed_1: 'room_bed_2',
    room_bed_2: 'room_bed_1',
  };
  const selected = original.furniture
    .filter((item) => !item.locked && destinations[item.roomId] !== undefined)
    .map((item) => item.id)
    .sort();
  const moves = new Map(alternative.moves.map((move) => [move.furnitureId, move]));
  expect(moves.size).toBe(alternative.moves.length);
  expect([...moves.keys()].sort()).toEqual(selected);

  for (const itemId of selected) {
    const move = moves.get(itemId);
    const before = original.furniture.find((item) => item.id === itemId);
    expect(move).toBeTruthy();
    expect(before).toBeTruthy();
    if (move === undefined || before === undefined) {
      continue;
    }
    expect(move.moveType).toBe('swap');
    expect(move.fromRoomId).toBe(before.roomId);
    expect(move.toRoomId).toBe(destinations[before.roomId]);
  }
}
