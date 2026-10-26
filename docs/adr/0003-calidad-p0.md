# ADR-0003: herramientas de calidad P0

## Estado

Aceptado en P0.

## Contexto

P0 debe dejar una base reproducible de lint, formato, tipado y pruebas para Python y TypeScript.

## Decisión

- Python: Ruff para lint y formato, mypy en modo estricto, pytest y pytest-cov.
- Web: ESLint, Prettier, TypeScript estricto y Vitest (runner incluido por Angular 21).
- CI de GitHub Actions con trabajos separados para Python y web.
- Pruebas de integración marcadas y omitidas si no existe `SPACEMIND_TEST_DATABASE_URL`.
- No se añaden Playwright ni pruebas E2E en P0; se incorporarán en P5.

## Consecuencias

- P0 se valida sin lógica de negocio.
- mypy queda como elección provisional; D-21 seguirá revisándose si el equipo prefiere pyright.
- Las comprobaciones son ejecutables en local sin servicios de pago.
