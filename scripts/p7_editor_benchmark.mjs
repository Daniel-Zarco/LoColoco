import { chromium } from '@playwright/test';

const baseURL = process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8080';

const browser = await chromium.launch({ channel: 'chrome', headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });

const started = Date.now();
await page.goto(baseURL);
await page.locator('app-plan-editor').waitFor({ state: 'visible' });
await page.locator('.version-badge').waitFor({ state: 'visible' });
const editorReadyMs = Date.now() - started;
const navigation = await page.evaluate(() => {
  const entry = performance.getEntriesByType('navigation')[0];
  if (!(entry instanceof PerformanceNavigationTiming)) {
    return null;
  }
  return {
    domContentLoadedMs: Math.round(entry.domContentLoadedEventEnd),
    loadMs: Math.round(entry.loadEventEnd),
    transferSizeBytes: entry.transferSize,
  };
});

await page.locator('.room-card').first().click();
const dialogStarted = Date.now();
await page.getByRole('button', { name: 'Generar alternativas' }).click();
await page.getByRole('dialog').waitFor({ state: 'visible' });
const dialogOpenMs = Date.now() - dialogStarted;

await page.getByRole('button', { name: 'Cerrar generación' }).click();
await page.setViewportSize({ width: 390, height: 844 });
const overflow = await page.evaluate(
  () => document.documentElement.scrollWidth > window.innerWidth,
);

console.log(
  JSON.stringify(
    {
      baseURL,
      editorReadyMs,
      dialogOpenMs,
      navigation,
      mobileOverflow: overflow,
    },
    null,
    2,
  ),
);

await browser.close();
