import { request } from '@playwright/test';

/**
 * Impide que Playwright escriba en la base de datos de desarrollo.
 * El stack E2E (docker-compose.e2e.yml) declara LOCOLOCO_ENVIRONMENT=e2e.
 */
export default async function globalSetup(): Promise<void> {
  const baseURL = process.env['E2E_BASE_URL'] ?? 'http://127.0.0.1:8090';

  const context = await request.newContext({ baseURL });
  try {
    const response = await context.get('/api/v1/meta');
    if (!response.ok()) {
      throw new Error(
        `No se pudo comprobar ${baseURL}/api/v1/meta (${response.status()}). ` +
          'Arranca el stack aislado con `npm run e2e:stack:up`.',
      );
    }
    const meta = (await response.json()) as { environment?: string };
    if (meta.environment !== 'e2e') {
      throw new Error(
        `E2E bloqueado: ${baseURL} responde environment=${meta.environment ?? 'desconocido'}. ` +
          'Playwright solo puede ejecutarse contra el stack aislado (environment=e2e).',
      );
    }
  } finally {
    await context.dispose();
  }
}
