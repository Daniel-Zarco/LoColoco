# ADR-0002: entorno local P0

## Estado

Aceptado en P0.

## Contexto

El MVP debe ejecutarse en local, con coste cero y sin servicios externos. P0 necesita demostrar que API y PostgreSQL se comunican y que el worker arranca.

## Decisión

- Docker Compose con `db`, `api`, `worker` y `web`.
- PostgreSQL 16, sin PostGIS.
- API y worker comparten imagen Python; el worker se arranca con otro comando.
- La API expone `/health` y `/ready`; `/ready` ejecuta `SELECT 1` contra PostgreSQL.
- La generación futura será asíncrona con worker y tabla de jobs; en P0 el worker no procesa trabajos.
- Configuración por variables de entorno con `.env.example`; sin credenciales reales.
- Puertos ligados a `127.0.0.1` por defecto.

## Consecuencias

- `docker compose up --build` debe levantar el entorno completo.
- Si Docker no está disponible, API y web pueden ejecutarse localmente con PostgreSQL en contenedor.
- La autenticación y el despliegue remoto quedan fuera de P0.
