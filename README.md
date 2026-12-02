# LoColoco

Monorepositorio de LoColoco, una aplicación para redistribuir mobiliario sobre planos de viviendas existentes.

Estado actual: **P0 cerrado**, **P1 implementado** (contrato canónico, catálogo, persistencia PostgreSQL/JSONB, versionado inmutable y API), **P2 implementado** (motor geométrico independiente con Shapely, validación y circulación), **P3 implementado** (solver independiente con CP-SAT, scoring fijo, diversidad, hasta 3 alternativas y validación), **P4 implementado** (jobs asíncronos, worker, cancelación, reintentos, aceptación y versionado), **P5 editor visual implementado** (SVG, edición local de mobiliario, undo/redo, zoom/pan y responsive), **P6 implementado** (carga API/demo, guardado versionado, jobs, comparación, aceptación, swap, export e historial) y **P7 implementado** (E2E, rendimiento, accesibilidad, seguridad, dependencias y arranque limpio) y **3D Fases 1, 2, 3 y 4 implementadas** (visor con Three.js, mobiliario procedural realista, materiales, paredes inteligentes, edición interactiva, comparación de alternativas y carga diferida). La IA de P8 queda fuera del MVP.

> Nota de compatibilidad: la base de datos, el rol, la contraseña y el volumen PostgreSQL conservan el nombre técnico `spacemind` para no perder datos. Consulta [`docs/RENAMING.md`](docs/RENAMING.md).

## Stack

- Angular 21 + TypeScript en `apps/web`.
- FastAPI + Pydantic en `apps/api`.
- Worker asíncrono en `apps/worker`.
- Paquetes Python en `libs/python`: dominio, geometría, solver, importadores, persistencia y visión futura.
- PostgreSQL 16 con JSONB (sin PostGIS) y migraciones Alembic.
- Docker Compose para el entorno de desarrollo.
- Ruff, mypy y pytest para Python; ESLint, Prettier, TypeScript y Vitest para la web.

## Estructura

```text
apps/
  api/                  FastAPI, routers P0/P1/P4 y validación de errores
  worker/               cola asíncrona, subproceso del solver y heartbeat
  web/                  editor visual SVG en Angular 21
libs/
  python/               dominio, importadores, persistencia y futuras fases
  ts/                   reservado para librerías TypeScript
contracts/              schemas JSON de plan y catálogo
data/catalog/           catálogo JSON propio
data/examples/          vivienda sintética de ejemplo
migrations/             migraciones Alembic
scripts/                generación de contratos
docs/
  PLAN.md
  ARCHITECTURE.md
  P0-STATUS.md
  P2-STATUS.md
  P3-STATUS.md
  P4-STATUS.md
  P5-STATUS.md
  P6-STATUS.md
  P7-STATUS.md
  UI-REDESIGN.md
  3D-ROADMAP.md
  3D-PHASE1.md
  3D-PHASE2.md
  3D-PHASE3.md
  3D-PHASE4.md
  HOME-EXAMPLE.md
  MODERN-HOME.md
  SWAP-BEHAVIOR.md
  RENAMING.md
  adr/                  decisiones de arquitectura
  evidence/             capturas de UI, 3D y rediseño
infra/docker/           Dockerfiles y configuración de nginx
tests/                  pruebas unitarias, de contrato e integración
```

## Requisitos

- Docker Desktop con Docker Compose v2.
- Python 3.11.
- [uv](https://docs.astral.sh/uv/) 0.13 o superior.
- Node.js 24 y npm 11.
- En Windows, PowerShell 5.1 o posterior.

Si `uv` no está en el `PATH`, usa `python -m uv` en lugar de `uv` o añade `%APPDATA%\Python\Python311\Scripts` al `PATH`.

## Configuración inicial

1. Copia el archivo de entorno de ejemplo:

   ```powershell
   Copy-Item .env.example .env
   ```

   Los valores son **placeholders de desarrollo**. No uses esas credenciales en producción.

2. Instala las dependencias Python del workspace:

   ```powershell
   uv sync --all-packages
   ```

3. Instala las dependencias de la web desde la raíz:

   ```powershell
   npm ci
   ```

## Arranque local con Docker Compose

```powershell
docker compose up --build
```

El servicio `migrate` aplica las migraciones Alembic antes de arrancar API y worker.

| Servicio    | URL local             | Comprobación                             |
| ----------- | --------------------- | ---------------------------------------- |
| Web (nginx) | http://localhost:8080 | Editor Angular P6 conectado a la API     |
| API         | http://localhost:8000 | `/health`, `/ready`, `/docs`             |
| PostgreSQL  | `127.0.0.1:5432`      | `pg_isready` dentro del contenedor `db`  |
| Worker      | sin puerto            | reclama jobs, heartbeat y ejecuta solver |
| Migrate     | one-shot              | termina tras `alembic upgrade head`      |

Endpoints de salud (sin cambios respecto a P0):

- `GET /health` y `GET /health/live`.
- `GET /ready` y `GET /health/ready`; devuelve `503` si PostgreSQL no responde.

Endpoints P1 bajo `/api/v1`:

- `GET /meta`
- `POST /projects`, `GET /projects`, `GET /projects/{projectId}`
- `POST /projects/{projectId}/plans/import`
- `POST /plans/{planId}/versions`
- `GET /plans/{planId}`, `GET /plans/{planId}/versions`
- `GET /plan-versions/{versionId}`, `POST /plan-versions/{versionId}/validate`
- `GET /plan-versions/{versionId}/export`
- `GET /furniture-catalog`

Endpoints P4 bajo `/api/v1`:

- `POST /redistributions` → `202` con `jobId` y `redistributionId`.
- `GET /redistributions/{id}` → estado, progreso y diagnóstico.
- `POST /redistributions/{id}/cancel` → cancelación `202`.
- `GET /redistributions/{id}/alternatives` → alternativas terminadas.
- `GET /alternatives/{id}` → detalle, movimientos, score y validación.
- `POST /alternatives/{id}/accept` → versión hija `201` tras revalidar.

La web proxya `/api/v1/*` y `/api/*` hacia la API. Por ejemplo, `http://localhost:8080/api/v1/meta` y `http://localhost:8080/api/health`.

Parar y limpiar:

```powershell
docker compose down
docker compose down -v
```

`down -v` elimina también el volumen de PostgreSQL.

## Migraciones

Con la API arrancada desde Compose, las migraciones se aplican automáticamente. Para ejecutarlas manualmente:

```powershell
$env:LOCOLOCO_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind"
uv run alembic upgrade head
```

## Datos de ejemplo

El catálogo de ejemplos incluye `data/examples/apartment_8_rooms_reference.json` (7 habitaciones y 28 muebles) y `data/examples/casa_moderna_3_dormitorios.json` (7 zonas y 34 muebles). `apartment_3_bedrooms.json` se conserva como fixture de regresión geométrica de P1. El proyecto de ejemplo con ambas viviendas se crea con `python scripts/seed_example_project.py`.

Importación manual:

```powershell
$project = Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/v1/projects `
  -ContentType "application/json" `
  -Body '{"name":"Vivienda ejemplo"}'

curl.exe -s -X POST `
  "http://localhost:8000/api/v1/projects/$($project.id)/plans/import" `
  -H "Content-Type: application/json" `
  --data-binary "@data/examples/apartment_3_bedrooms.json"
```

## Desarrollo sin contenedores para API/web/worker

1. Levanta PostgreSQL y aplica migraciones:

   ```powershell
   docker compose up db
   $env:LOCOLOCO_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind"
   uv run alembic upgrade head
   ```

2. API:

   ```powershell
   uv run uvicorn locoloco_api.main:app --reload --host 0.0.0.0 --port 8000
   ```

3. Worker:

   ```powershell
   uv run python -m locoloco_worker.main
   ```

4. Web:

   ```powershell
   npm run web:start
   ```

## Comprobaciones de calidad

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest --cov
uv run python scripts/generate_contracts.py --check

npm run lint:js
npm run format:js:check
npm run typecheck:js
npm run typecheck:e2e
npm run web:test
npm run web:build
```

Las pruebas E2E usan Chrome instalado y un **stack Docker aislado** (`docker-compose.e2e.yml`): base `locoloco_e2e_test`, volumen `locoloco_e2e_postgres_data`, puertos 8090 (web), 8001 (API) y 5434 (PostgreSQL). Playwright rechaza cualquier entorno cuyo `/api/v1/meta` no devuelva `environment=e2e`, por lo que no puede contaminar la base de desarrollo.

```powershell
# Arranca, limpia la BD E2E, valida el entorno y ejecuta Playwright
npm run e2e:test:isolated

# Alternativa por pasos
npm run e2e:stack:up
npm run e2e:test
npm run e2e:stack:down

# Elimina también el volumen E2E
npm run e2e:stack:destroy
```

`npm run e2e:test` usa por defecto `http://127.0.0.1:8090`. Para otro entorno aislado que también exponga `environment=e2e`, define `E2E_BASE_URL`.

Los proyectos de prueba históricos se inventariaron con `scripts/m1-test-projects-report.sql` y se eliminaron en M1 tras autorización, copia de seguridad verificada y limpieza transaccional. La base de desarrollo queda con el proyecto `Viviendas de ejemplo`; consulta `docs/M1-AUDIT.md`.

Benchmarks locales reproducibles:

```powershell
$env:P7_API_BASE = "http://127.0.0.1:8080"
uv run python scripts/p7_benchmark.py
$env:E2E_BASE_URL = "http://127.0.0.1:8080"
node scripts/p7_editor_benchmark.mjs
```

Las pruebas de integración necesitan una base de pruebas separada para poder truncar datos:

```powershell
docker compose exec db createdb -U spacemind locoloco_test
$env:LOCOLOCO_TEST_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/locoloco_test"
uv run pytest -m integration
```

La prueba se omite si `LOCOLOCO_TEST_DATABASE_URL` no está definida. Las migraciones se aplican automáticamente al iniciar la sesión de pruebas de integración.

Protección de datos: las pruebas destructivas exigen una URL explícita, PostgreSQL en localhost, nombre de base terminado en `_test`, sin `prod` y distinto de `LOCOLOCO_DATABASE_URL`. Si alguna comprobación falla, la sesión aborta **antes** de migrar o truncar datos.

## Variables de entorno

| Variable                                      | Uso                                     | Default local                                                           |
| --------------------------------------------- | --------------------------------------- | ----------------------------------------------------------------------- |
| `LOCOLOCO_ENVIRONMENT`                        | Entorno de ejecución                    | `development`                                                           |
| `POSTGRES_DB`                                 | Base de datos                           | `spacemind`                                                             |
| `POSTGRES_USER`                               | Usuario de PostgreSQL                   | `spacemind`                                                             |
| `POSTGRES_PASSWORD`                           | Contraseña de desarrollo                | `spacemind_dev`                                                         |
| `POSTGRES_PORT`                               | Puerto local publicado por PostgreSQL   | `5432`                                                                  |
| `LOCOLOCO_DATABASE_URL`                       | URL SQLAlchemy/psycopg                  | `postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind` |
| `LOCOLOCO_CORS_ORIGINS`                       | Orígenes permitidos, separados por coma | `http://localhost:4200,http://localhost:8080`                           |
| `LOCOLOCO_CATALOG_PATH`                       | Ruta del catálogo JSON                  | `data/catalog/furniture-catalog.json`                                   |
| `LOCOLOCO_MAX_ROOMS_PER_PLAN`                 | Límite de habitaciones por plano        | `10`                                                                    |
| `LOCOLOCO_MAX_FURNITURE_PER_PLAN`             | Límite de muebles por plano             | `50`                                                                    |
| `LOCOLOCO_MIN_DIVERSITY_MM`                   | Umbral por defecto de diversidad        | `300`                                                                   |
| `LOCOLOCO_DEFAULT_SOLVE_SECONDS`              | Tiempo de resolución por defecto        | `90`                                                                    |
| `LOCOLOCO_MAX_SOLVE_SECONDS`                  | Tiempo máximo aceptado por petición     | `120`                                                                   |
| `LOCOLOCO_POLL_AFTER_MS`                      | Intervalo sugerido de polling           | `1000`                                                                  |
| `LOCOLOCO_WORKER_POLL_SECONDS`                | Intervalo de espera del worker          | `5`                                                                     |
| `LOCOLOCO_WORKER_LOCK_TIMEOUT_SECONDS`        | Recuperación de jobs sin heartbeat      | `30`                                                                    |
| `LOCOLOCO_WORKER_HEARTBEAT_SECONDS`           | Heartbeat del worker                    | `5`                                                                     |
| `LOCOLOCO_WORKER_BACKOFF_SECONDS`             | Backoff de reintentos                   | `5`                                                                     |
| `LOCOLOCO_WORKER_MAX_ATTEMPTS`                | Intentos máximos                        | `2`                                                                     |
| `LOCOLOCO_WORKER_HARD_TIMEOUT_MARGIN_SECONDS` | Margen del tope duro del subproceso     | `30`                                                                    |

No se usan secretos reales en el repositorio. `.env` está excluido por `.gitignore`.

## Alcance P1

Incluido:

- Entidades y esquemas tipados de proyectos, planes, versiones, habitaciones, muros, huecos, muebles y catálogo.
- JSON canónico `0.1.0` en milímetros enteros.
- Validación estructural, referencias, dimensiones, límites y versión de catálogo.
- Catálogo JSON propio de mobiliario genérico rectangular.
- Persistencia PostgreSQL + JSONB, migraciones, repositorios y versiones inmutables con triggers.
- API de proyectos, importación, consulta, validación, exportación e historial de versiones.
- Datos de ejemplo y pruebas unitarias, de contrato e integración.

Fuera del alcance de P1:

- Solver, optimización, propuestas, jobs de redistribución, IA y editor visual.
- Autenticación y despliegue remoto.

## Alcance P4

Incluido:

- Jobs asíncronos en PostgreSQL con reclamación atómica, heartbeat y reintentos.
- Worker con subproceso del solver, cancelación, timeout duro y recuperación tras reinicio.
- API de generación, estado, alternativas, cancelación y aceptación.
- Persistencia de diagnósticos, snapshots, movimientos y validación.
- Revalidación geométrica y creación de versión hija inmutable al aceptar.

Fuera del alcance de P4:

- Flujo de generación, comparación y aceptación desde la UI; cubierto por P6.
- Importación automática, IA y valoración aprendida (P8).

## Alcance P5

Incluido:

- Editor visual SVG responsive sobre Angular 21.
- Render de habitaciones, muros, puertas, ventanas y mobiliario desde el JSON canónico.
- Selección, arrastre con snap, rotación, bloqueos, medidas y undo/redo.
- Zoom, pan, ajuste a pantalla, capas y selección de una o dos habitaciones.
- Inspector de propiedades, avisos locales, estados vacíos y accesibilidad básica.

La integración con API, worker y PostgreSQL se completa en P6.

## Alcance P6

Incluido:

- Carga de proyectos, planos y versiones desde `/api/v1`, con modo demo local identificado.
- Guardado de cambios validados como versiones hijas inmutables y resolución de conflictos `409`.
- Historial de versiones y apertura de versiones históricas en solo lectura.
- Selección de alcance, bloqueos, redistribución y `swap` entre dos habitaciones.
- Creación de jobs, polling con backoff, cancelación, timeout, resultados parciales e infactibilidad.
- Hasta tres alternativas con scoring, movimientos, diagnósticos y comparación SVG con el original.
- Aceptación de alternativa con revalidación en servidor y actualización del editor.
- Exportación JSON canónica y protección de cambios locales ante navegación, recarga y aceptación.

Fuera del alcance de P6:

- Importación manual de archivos desde la UI.
- Endurecimiento de P7 e IA de P8, completados o planificados en sus fases.

## Alcance P7

Incluido:

- Suite E2E automatizada con Playwright y Chrome para el flujo completo del MVP.
- Escenarios de `409`, cancelación, reconexión, protección de cambios y estados de carga.
- Auditoría axe WCAG A/AA del editor y del diálogo, navegación por teclado y responsive.
- Cabeceras de seguridad nginx, CORS local negativo y auditoría de dependencias.
- Benchmarks reproducibles de API, solver y editor.
- Arranque desde volumen limpio, migraciones e integridad de datos.
- Corrección del commit explícito antes de responder en endpoints de escritura, evitando carreras lectura-tras-escritura.

Fuera del alcance de P7:

- i18n externalizada con catálogos de mensajes; la UI mantiene español y `lang="es"`.
- Pruebas de carga prolongadas, penetración y lectores de pantalla reales.
- Importación automática DXF/PDF e IA de P8.

## Solución de problemas

- **`docker compose` no conecta**: inicia Docker Desktop y espera a que el motor esté disponible (`docker info`).
- **Puerto ocupado**: cambia `8000` o `8080` en `docker-compose.yml`, o define `POSTGRES_PORT` (por ejemplo, `5433`) si ya tienes PostgreSQL local en `5432`. Si ejecutas API/worker fuera de Docker, actualiza también `LOCOLOCO_DATABASE_URL` con ese puerto.
- **`/ready` devuelve 503**: revisa el contenedor `db` con `docker compose ps` y `docker compose logs db`.
- **Error de contraseña de PostgreSQL**: si cambiaste `.env` después de crear el volumen, ejecuta `docker compose down -v` y vuelve a arrancar.
- **Integración omitida**: define `LOCOLOCO_TEST_DATABASE_URL` como se indica arriba.
- **Migración fallida**: revisa `docker compose logs migrate` y ejecuta de nuevo `docker compose up -d migrate`.

## Estado

- P0: [`docs/P0-STATUS.md`](docs/P0-STATUS.md).
- P1: [`docs/P1-STATUS.md`](docs/P1-STATUS.md).
- P2: [`docs/P2-STATUS.md`](docs/P2-STATUS.md).
- P3: [`docs/P3-STATUS.md`](docs/P3-STATUS.md).
- P4: [`docs/P4-STATUS.md`](docs/P4-STATUS.md).
- P5: [`docs/P5-STATUS.md`](docs/P5-STATUS.md).
- P6: [`docs/P6-STATUS.md`](docs/P6-STATUS.md).
- P7: [`docs/P7-STATUS.md`](docs/P7-STATUS.md).
- Rediseño UI/UX: [`docs/UI-REDESIGN.md`](docs/UI-REDESIGN.md).
- 3D Fase 1: [`docs/3D-PHASE1.md`](docs/3D-PHASE1.md).
- 3D Fase 2: [`docs/3D-PHASE2.md`](docs/3D-PHASE2.md).
- 3D Fase 3: [`docs/3D-PHASE3.md`](docs/3D-PHASE3.md).
- 3D Fase 4: [`docs/3D-PHASE4.md`](docs/3D-PHASE4.md).
- Auditoría M1: [`docs/M1-AUDIT.md`](docs/M1-AUDIT.md).
- Despliegue público gratuito: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).
- Vivienda de referencia: [`docs/HOME-EXAMPLE.md`](docs/HOME-EXAMPLE.md).
- Vivienda moderna de ejemplo: [`docs/MODERN-HOME.md`](docs/MODERN-HOME.md).
- Intercambio entre habitaciones: [`docs/SWAP-BEHAVIOR.md`](docs/SWAP-BEHAVIOR.md).
- Roadmap 3D: [`docs/3D-ROADMAP.md`](docs/3D-ROADMAP.md).
