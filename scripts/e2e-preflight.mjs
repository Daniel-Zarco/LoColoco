const baseURL = process.env['E2E_BASE_URL'] ?? 'http://127.0.0.1:8090';

async function readJson(path) {
  const response = await fetch(`${baseURL}${path}`);
  if (!response.ok) {
    throw new Error(`${path} respondió HTTP ${response.status}`);
  }
  return response.json();
}

const meta = await readJson('/api/v1/meta');
if (meta.environment !== 'e2e') {
  throw new Error(
    `Preflight bloqueado: ${baseURL} tiene environment=${meta.environment ?? 'desconocido'}. ` +
      'Usa el stack aislado (docker-compose.e2e.yml + npm run e2e:stack:up).',
  );
}

const projects = await readJson('/api/v1/projects');
if (!Array.isArray(projects) || projects.length !== 0) {
  throw new Error(
    `Preflight bloqueado: la base E2E tiene ${Array.isArray(projects) ? projects.length : '?'} ` +
      'proyectos. Ejecuta `npm run e2e:stack:reset-db` antes de volver a probar.',
  );
}

console.log(`Preflight OK: ${baseURL} · environment=${meta.environment} · 0 proyectos.`);
