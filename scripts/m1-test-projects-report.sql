-- Inventario SOLO LECTURA de proyectos de prueba en la BD de desarrollo.
-- No borra ni modifica datos. Ejecutar con:
--   docker compose exec -T db psql -U spacemind -d spacemind -v ON_ERROR_STOP=1 -f -

WITH classify AS (
  SELECT
    id,
    name,
    created_at,
    CASE
      WHEN name LIKE 'P7 E2E%' THEN 'Playwright P7'
      WHEN name LIKE 'Ejemplos E2E%' THEN 'Playwright ejemplos'
      WHEN name ILIKE '%evidence%' OR name ILIKE '%evidencia%' OR name LIKE '3D Fase 2 perf%'
        THEN 'Evidencia / benchmark manual'
      WHEN name ILIKE '%smoke%' OR name LIKE 'P6 UI E2E%' THEN 'Smoke manual'
      WHEN name ~ '^3D .* [0-9]+-[0-9a-f]+$' THEN 'Playwright 3D'
      ELSE 'Revisar manualmente'
    END AS grupo
  FROM projects
)
SELECT grupo, count(*) AS proyectos, min(created_at) AS primero, max(created_at) AS ultimo
FROM classify
GROUP BY grupo
ORDER BY grupo;

SELECT count(*) AS total_proyectos FROM projects;

SELECT id, name, created_at
FROM projects
WHERE name NOT LIKE 'P7 E2E%'
  AND name NOT LIKE 'Ejemplos E2E%'
  AND name NOT ILIKE '%evidence%'
  AND name NOT ILIKE '%evidencia%'
  AND name NOT LIKE '3D Fase 2 perf%'
  AND name NOT ILIKE '%smoke%'
  AND name NOT LIKE 'P6 UI E2E%'
  AND name !~ '^3D .* [0-9]+-[0-9a-f]+$'
ORDER BY created_at;

SELECT pl.id, pl.project_id, pl.name, pl.created_at
FROM plans pl
WHERE NOT EXISTS (SELECT 1 FROM projects p WHERE p.id = pl.project_id)
ORDER BY pl.created_at;
