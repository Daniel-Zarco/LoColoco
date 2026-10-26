# Estado de P0 — Fundamentos

| Campo | Valor |
|---|---|
| Fecha | 2026-10-26 |
| Estado | Completado con incidencias no bloqueantes |
| Alcance | Estructura, entorno local, salud, calidad y documentación |
| Implementación P1+ | No iniciada |

## 1. Entorno de validación

| Herramienta | Versión |
|---|---|
| Windows | win32 |
| Python | 3.11.0 |
| uv | 0.13.5 |
| Node.js | 24.14.0 |
| npm | 11.9.0 |
| Angular CLI | 21.2.28 (proyecto); 21.2.23 (global) |
| undici | 7.30.1 (override) |
| Docker | 29.7.2 |
| Docker Compose | 5.5.1 |
| PostgreSQL | 16-alpine |

## 2. Estructura creada

- `apps/api`: FastAPI con `/health`, `/health/live`, `/ready` y `/health/ready`.
- `apps/worker`: worker asíncrono esqueleto, comprobación de PostgreSQL e idle loop.
- `apps/web`: Angular 21 con página P0, Vitest y build de producción.
- `libs/python`: `spacemind_domain`, `spacemind_geometry`, `spacemind_solver`, `spacemind_importers`, `spacemind_persistence` y `spacemind_vision`.
- `infra/docker`: imagen Python compartida por API y worker, imagen web con nginx y proxy `/api`.
- `docker-compose.yml`: PostgreSQL, API, worker y web.
- `tests`: salud de API, integración con PostgreSQL y paquetes/worker.
- `docs/adr`: ADR-0001, ADR-0002 y ADR-0003 de P0.
- `.env.example`, README, CI, configuración de Ruff/mypy/pytest y ESLint/Prettier/TypeScript/Vitest.

## 3. Validaciones ejecutadas

| Comprobación | Resultado |
|---|---|
| `uv sync --all-packages` | OK; 48 paquetes instalados |
| `uv run ruff check .` | OK |
| `uv run ruff format --check .` | OK, 30 archivos |
| `uv run mypy` | OK, 12 archivos fuente |
| `uv run pytest` | 13 passed, 2 integration incluidas con base real |
| Cobertura Python | 94 % total; worker 87 % |
| `npm install` | OK |
| `npm ci` | OK; lockfile reproducible |
| `npm audit` | **0 vulnerabilidades** con override de `undici` 7.30.1 |
| `npm run lint:js` | OK |
| `npm run format:js:check` | OK |
| `npm run typecheck:js` | OK |
| `npm run web:test` | 2 tests passed |
| `npm run web:build` | OK; build en `apps/web/dist/web/browser` |
| `docker compose config` | OK |
| `docker compose build` | OK; imágenes `spacemind-api`, `spacemind-worker`, `spacemind-web` |
| `docker compose up` | OK; `db`, `api` y `web` healthy; worker ejecutándose |
| `GET /health` | 200 `{"status":"ok",...}` |
| `GET /health/live` | 200 |
| `GET /ready` | 200 `{"status":"ready","checks":{"database":"ok"}}` |
| `GET /health/ready` | 200 |
| `GET /docs` | 200 |
| Web `http://localhost:8080` | 200; título SpaceMind |
| Proxy web → API `http://localhost:8080/api/health` | 200; `{"status":"ok",...}` |
| Comunicación API → PostgreSQL | Verificada con `SELECT 1` desde `/ready` |
| Arranque del worker | Log: `SpaceMind worker P0 ready (solver=0.1.0); no jobs are processed yet` |

Al finalizar la validación, los contenedores se dejaron en ejecución (`db`, `api`, `web` y `worker`).

La integración se ejecutó con PostgreSQL publicado en `127.0.0.1:5433`:

```powershell
$env:SPACEMIND_TEST_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5433/spacemind"
uv run pytest -m integration
```

## 4. Incidencias y limitaciones

1. **Puerto 5432 ocupado por PostgreSQL local.** La validación usó `POSTGRES_PORT=5433`. El Compose soporta el override y el README lo documenta. El default sigue siendo `5432`.
2. **`localhost` resolvía a IPv6 y bloqueaba la conexión al PostgreSQL publicado por Docker.** Los defaults, `.env.example`, README y pruebas usan `127.0.0.1` para la conexión desde el host.
3. **Docker Desktop no estaba iniciado.** Se inició para validar los contenedores.
4. **`undici` vulnerable en `@angular/build` 21.2.28.** Se aplicó un `override` compatible de `undici` 7.30.1 (release de seguridad, sin cambio mayor de Angular). `npm audit` pasa a 0 vulnerabilidades y build/tests funcionan. Efecto secundario: `npm ls` marca la dependencia como `invalid` porque `@angular/build` fija exactamente `7.29.1`; no se fuerza ningún upgrade mayor de Angular. Se retirará el override cuando exista una versión 21.x de `@angular/build` con `undici` parcheado.
5. **Aviso de deprecación de Starlette/TestClient** recomendando `httpx2`. Los tests pasan; se revisará al actualizar la cadena de testing en P1/P5.
6. **Sin `.env` real.** La validación usó valores por defecto de Compose y variables de entorno de la shell. `.env.example` no contiene credenciales reales.
7. **Nginx conservaba la IP antigua de la API al recrear el contenedor.** Se añadió el resolver DNS interno de Docker (`127.0.0.11`) y se recreó la web; el proxy `/api/health` devuelve 200.
8. **`uv` quedó instalado en el directorio de usuario y no estaba en el `PATH`.** Las validaciones usaron la ruta completa; el README documenta `python -m uv` como alternativa y cómo añadir el directorio al `PATH`.

### Vulnerabilidades

- `npm audit`: **0 vulnerabilidades**.
- Override aplicado: `undici 7.30.1` para `@angular/build@21.2.28` y `jsdom@28.1.0`.
- No se aplicó ningún upgrade mayor de Angular ni de `@angular/build`.
- Advertencia residual: `npm ls undici` reporta `invalid` por el pin exacto de `@angular/build`; no afecta a build, tests ni `npm ci`.
- No quedan vulnerabilidades conocidas reportadas por `npm audit`.

## 5. Pruebas no ejecutadas

- Playwright/E2E: fuera de P0; se planifica para P5.
- Benchmarks de solver y pruebas de carga: requieren P3/P7.
- Pruebas de negocio P1+: contrato de plano, importación, geometría, solver y versionado.
- Dependencias pesadas de P3 (`OR-Tools`, `Shapely`) no se instalan en P0; quedan como extras del paquete `spacemind-solver`.
- Validación visual del editor SVG: requiere P5.
- Autenticación y despliegue remoto: fuera de alcance.

## 6. Estado

P0 queda **completado** para el alcance documentado. La base permite iniciar P1 sin adelantar lógica de dominio, solver, importación ni editor.

P1 se implementó en una fase posterior; consulta el README para el contrato, la API y las migraciones. El commit inicial de P0 no se ha publicado con push.
