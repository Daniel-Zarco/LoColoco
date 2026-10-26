# SpaceMind

Monorepositorio de SpaceMind, una aplicación para redistribuir mobiliario sobre planos de viviendas existentes.

Esta entrega corresponde a **P0 — Fundamentos**: estructura del monorepositorio, entorno local, servicios mínimos, herramientas de calidad y documentación. **No incluye funcionalidad de P1+** (contrato de plano, geometría, solver, generación de propuestas ni editor).

## Stack

- Angular 21 + TypeScript en `apps/web`.
- FastAPI + Pydantic en `apps/api`.
- Worker asíncrono en `apps/worker`.
- Paquetes Python en `libs/python`: dominio, geometría, solver, importadores, persistencia y visión futura.
- PostgreSQL 16 con JSONB (sin PostGIS) como base de datos local.
- Docker Compose para el entorno de desarrollo.
- Ruff, mypy y pytest para Python; ESLint, Prettier, TypeScript y Vitest para la web.

## Estructura

```text
apps/
  api/                  FastAPI y endpoints de salud
  worker/               esqueleto del worker asíncrono
  web/                  aplicación Angular
libs/
  python/               paquetes del dominio y futuras fases
  ts/                   reservado para librerías TypeScript
contracts/              contratos JSON/OpenAPI (P1)
data/catalog/           catálogo JSON propio (P1)
docs/
  PLAN.md
  ARCHITECTURE.md
  P0-STATUS.md
  adr/                  decisiones de arquitectura iniciales
infra/docker/           Dockerfiles y configuración de nginx
tests/                  pruebas de API, integración y paquetes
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

Servicios:

| Servicio    | URL local             | Comprobación                            |
| ----------- | --------------------- | --------------------------------------- |
| Web (nginx) | http://localhost:8080 | Interfaz Angular de P0                  |
| API         | http://localhost:8000 | `/health`, `/ready`, `/docs`            |
| PostgreSQL  | `127.0.0.1:5432`      | `pg_isready` dentro del contenedor `db` |
| Worker      | sin puerto            | logs de arranque y heartbeat            |

Endpoints de salud:

- `GET /health` y `GET /health/live`: la API está viva.
- `GET /ready` y `GET /health/ready`: la API puede ejecutar `SELECT 1` contra PostgreSQL; devuelve `503` si la base no responde.
- La web proxya `/api/*` hacia la API: `http://localhost:8080/api/health`.

Parar y limpiar:

```powershell
docker compose down
docker compose down -v
```

`down -v` elimina también el volumen de PostgreSQL.

## Desarrollo sin contenedores para API/web/worker

1. Levanta solo PostgreSQL:

   ```powershell
   docker compose up db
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

El worker y la API leen `SPACEMIND_DATABASE_URL` desde `.env` (por defecto, `127.0.0.1:5432`). Docker Compose sobrescribe esa URL para usar el host `db`.

## Comprobaciones de calidad

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest --cov

npm run lint:js
npm run format:js:check
npm run typecheck:js
npm run web:test
npm run web:build
```

Prueba de integración con PostgreSQL real:

```powershell
$env:SPACEMIND_TEST_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind"
uv run pytest -m integration
```

La prueba se omite si `SPACEMIND_TEST_DATABASE_URL` no está definida.

Comprobación de comunicación entre API y PostgreSQL:

```powershell
Invoke-RestMethod http://localhost:8000/ready
```

Respuesta esperada:

```json
{ "status": "ready", "checks": { "database": "ok" } }
```

## Variables de entorno

| Variable                        | Uso                                     | Default local                                                           |
| ------------------------------- | --------------------------------------- | ----------------------------------------------------------------------- |
| `SPACEMIND_ENVIRONMENT`         | Entorno de ejecución                    | `development`                                                           |
| `POSTGRES_DB`                   | Base de datos                           | `spacemind`                                                             |
| `POSTGRES_USER`                 | Usuario de PostgreSQL                   | `spacemind`                                                             |
| `POSTGRES_PASSWORD`             | Contraseña de desarrollo                | `spacemind_dev`                                                         |
| `POSTGRES_PORT`                 | Puerto local publicado por PostgreSQL   | `5432`                                                                  |
| `SPACEMIND_DATABASE_URL`        | URL SQLAlchemy/psycopg                  | `postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind` |
| `SPACEMIND_CORS_ORIGINS`        | Orígenes permitidos, separados por coma | `http://localhost:4200,http://localhost:8080`                           |
| `SPACEMIND_WORKER_POLL_SECONDS` | Intervalo de espera del worker          | `5`                                                                     |

No se usan secretos reales en el repositorio. `.env` está excluido por `.gitignore`.

## Alcance de P0

Incluido:

- Estructura modular del monorepositorio.
- Esqueletos de API, worker, solver y paquetes de dominio.
- Docker Compose con PostgreSQL, API, worker y web.
- Endpoints `/health` y `/ready` con comprobación de PostgreSQL.
- Lint, formato, tipado y pruebas.
- README, ADRs, catálogo de licencias y estado de validación.

Excluido:

- Modelo de datos P1, importación JSON, geometría, OR-Tools, propuestas, editor SVG, persistencia de planos y cualquier funcionalidad de negocio.
- Autenticación, despliegue en la nube y APIs de IA de pago.

## Solución de problemas

- **`docker compose` no conecta**: inicia Docker Desktop y espera a que el motor esté disponible (`docker info`).
- **Puerto ocupado**: cambia `8000` o `8080` en `docker-compose.yml`, o define `POSTGRES_PORT` (por ejemplo, `5433`) si ya tienes PostgreSQL local en `5432`. Si ejecutas API/worker fuera de Docker, actualiza también `SPACEMIND_DATABASE_URL` con ese puerto.
- **`/ready` devuelve 503**: revisa el contenedor `db` con `docker compose ps` y `docker compose logs db`.
- **Error de contraseña de PostgreSQL**: si cambiaste `.env` después de crear el volumen, ejecuta `docker compose down -v` y vuelve a arrancar.
- **Integración omitida**: define `SPACEMIND_TEST_DATABASE_URL` como se indica arriba.

## Estado

El estado detallado de P0 y las pruebas ejecutadas están en [`docs/P0-STATUS.md`](docs/P0-STATUS.md).
