# SpaceMind

Monorepositorio de SpaceMind, una aplicación para redistribuir mobiliario sobre planos de viviendas existentes.

Estado actual: **P0 cerrado**, **P1 implementado** (contrato canónico, catálogo, persistencia PostgreSQL/JSONB, versionado inmutable y API), **P2 implementado** (motor geométrico independiente con Shapely, validación y circulación) y **P3 implementado** (solver independiente con CP-SAT, scoring fijo, diversidad, hasta 3 alternativas y validación). La API de jobs, la persistencia de alternativas, la aceptación/versionado, la IA y el editor visual quedan fuera de esta fase.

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
  api/                  FastAPI, routers P0/P1 y validación de errores
  worker/               esqueleto del worker asíncrono
  web/                  aplicación Angular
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
  adr/                  decisiones de arquitectura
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

| Servicio    | URL local             | Comprobación                            |
| ----------- | --------------------- | --------------------------------------- |
| Web (nginx) | http://localhost:8080 | Interfaz Angular de P0                  |
| API         | http://localhost:8000 | `/health`, `/ready`, `/docs`            |
| PostgreSQL  | `127.0.0.1:5432`      | `pg_isready` dentro del contenedor `db` |
| Worker      | sin puerto            | logs de arranque y heartbeat            |
| Migrate     | one-shot              | termina tras `alembic upgrade head`     |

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

La web proxya `/api/*` hacia la API: `http://localhost:8080/api/health`.

Parar y limpiar:

```powershell
docker compose down
docker compose down -v
```

`down -v` elimina también el volumen de PostgreSQL.

## Migraciones

Con la API arrancada desde Compose, las migraciones se aplican automáticamente. Para ejecutarlas manualmente:

```powershell
$env:SPACEMIND_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind"
uv run alembic upgrade head
```

## Datos de ejemplo

El plano sintético de ejemplo está en `data/examples/apartment_3_bedrooms.json`: 3 dormitorios, 2 baños, cocina, distribuidor y salón, con 36 muebles. Referencia el catálogo `2026.10`.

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
   $env:SPACEMIND_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind"
   uv run alembic upgrade head
   ```

2. API:

   ```powershell
   uv run uvicorn spacemind_api.main:app --reload --host 0.0.0.0 --port 8000
   ```

3. Worker:

   ```powershell
   uv run python -m spacemind_worker.main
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
npm run web:test
npm run web:build
```

Las pruebas de integración necesitan una base de pruebas separada para poder truncar datos:

```powershell
docker compose exec db createdb -U spacemind spacemind_test
$env:SPACEMIND_TEST_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind_test"
uv run pytest -m integration
```

La prueba se omite si `SPACEMIND_TEST_DATABASE_URL` no está definida. Las migraciones se aplican automáticamente al iniciar la sesión de pruebas de integración.

Protección de datos: las pruebas destructivas exigen una URL explícita, PostgreSQL en localhost, nombre de base terminado en `_test`, sin `prod` y distinto de `SPACEMIND_DATABASE_URL`. Si alguna comprobación falla, la sesión aborta **antes** de migrar o truncar datos.

## Variables de entorno

| Variable                           | Uso                                     | Default local                                                           |
| ---------------------------------- | --------------------------------------- | ----------------------------------------------------------------------- |
| `SPACEMIND_ENVIRONMENT`            | Entorno de ejecución                    | `development`                                                           |
| `POSTGRES_DB`                      | Base de datos                           | `spacemind`                                                             |
| `POSTGRES_USER`                    | Usuario de PostgreSQL                   | `spacemind`                                                             |
| `POSTGRES_PASSWORD`                | Contraseña de desarrollo                | `spacemind_dev`                                                         |
| `POSTGRES_PORT`                    | Puerto local publicado por PostgreSQL   | `5432`                                                                  |
| `SPACEMIND_DATABASE_URL`           | URL SQLAlchemy/psycopg                  | `postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind` |
| `SPACEMIND_CORS_ORIGINS`           | Orígenes permitidos, separados por coma | `http://localhost:4200,http://localhost:8080`                           |
| `SPACEMIND_CATALOG_PATH`           | Ruta del catálogo JSON                  | `data/catalog/furniture-catalog.json`                                   |
| `SPACEMIND_MAX_ROOMS_PER_PLAN`     | Límite de habitaciones por plano        | `10`                                                                    |
| `SPACEMIND_MAX_FURNITURE_PER_PLAN` | Límite de muebles por plano             | `50`                                                                    |
| `SPACEMIND_MIN_DIVERSITY_MM`       | Umbral futuro de diversidad             | `300`                                                                   |
| `SPACEMIND_WORKER_POLL_SECONDS`    | Intervalo de espera del worker          | `5`                                                                     |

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

Fuera de alcance:

- Solver, optimización, propuestas, jobs de redistribución, IA y editor visual.
- Autenticación y despliegue remoto.

## Solución de problemas

- **`docker compose` no conecta**: inicia Docker Desktop y espera a que el motor esté disponible (`docker info`).
- **Puerto ocupado**: cambia `8000` o `8080` en `docker-compose.yml`, o define `POSTGRES_PORT` (por ejemplo, `5433`) si ya tienes PostgreSQL local en `5432`. Si ejecutas API/worker fuera de Docker, actualiza también `SPACEMIND_DATABASE_URL` con ese puerto.
- **`/ready` devuelve 503**: revisa el contenedor `db` con `docker compose ps` y `docker compose logs db`.
- **Error de contraseña de PostgreSQL**: si cambiaste `.env` después de crear el volumen, ejecuta `docker compose down -v` y vuelve a arrancar.
- **Integración omitida**: define `SPACEMIND_TEST_DATABASE_URL` como se indica arriba.
- **Migración fallida**: revisa `docker compose logs migrate` y ejecuta de nuevo `docker compose up -d migrate`.

## Estado

- P0: [`docs/P0-STATUS.md`](docs/P0-STATUS.md).
- P1: [`docs/P1-STATUS.md`](docs/P1-STATUS.md).
- P2: [`docs/P2-STATUS.md`](docs/P2-STATUS.md).
