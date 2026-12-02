# Despliegue público 100 % gratuito: Render + Vercel + Neon

| Campo          | Valor                                                    |
| -------------- | -------------------------------------------------------- |
| Fecha          | 2026-12-02                                               |
| Objetivo       | Beta pública de portfolio con coste obligatorio de 0 €   |
| Estado         | Preparado para desplegar; **no desplegado**              |
| Frontend       | Vercel Hobby                                             |
| Base de datos  | Neon Free                                                |
| API + worker   | Render Free, un único web service                        |
| HTTPS          | Vercel y Render (TLS automático)                         |
| Coste previsto | **0 €/mes** dentro de las cuotas gratuitas               |
| Git            | Sin commit ni push                                       |

## 1. Arquitectura

```text
Vercel Hobby (Angular estático)
        |
        | HTTPS + rewrite /api/*
        v
Render Free (un solo web service)
  supervisor
    ├── uvicorn locoloco_api.main:app
    └── python -m locoloco_worker.main
        |
        v
Neon Free PostgreSQL
```

Render Free ofrece **0,1 CPU y 512 MB de RAM** por web service. No incluye
background workers gratuitos, por eso la API y el worker se ejecutan en el
mismo contenedor mediante `apps/api/src/locoloco_api/supervisor.py`. El
supervisor reenvía `SIGTERM`/`SIGINT`, termina ambos hijos y devuelve el código
del proceso que falle para que Render reinicie el servicio. La cola sigue en
PostgreSQL y el solver se ejecuta en un subproceso con tope duro.

Render termina TLS y publica el servicio en `https://<servicio>.onrender.com`.

### 1.1 Por qué el motor se ha adaptado

El límite de 0,1 CPU hace que cualquier trabajo geométrico repetido domine el
tiempo. Sin optimizar, una redistribución moderna rondaba los 30–39 s y el swap
moderno agotaba los 60 s sin devolver alternativas. Las optimizaciones aplicadas
son internas y **no relajan ninguna restricción**:

- circulación vectorizada con NumPy/Shapely 2 en lugar de una llamada a Shapely
  por celda;
- validación enfocada: la planta base se valida una vez y cada propuesta solo
  recalcula las habitaciones cuyos muebles se han movido; las métricas del
  resto se reutilizan;
- grafo de conflictos con barrido espacial por bounding boxes y reutilización
  de huellas/zonas ya calculadas;
- buffer de pared, zonas de uso y comprobaciones de solape con precheck de
  bounding box;
- modelo CP-SAT construido una vez por alternativa y ampliado de forma
  incremental con cada asignación rechazada;
- pool de candidatos de producción limitado a **30 por mueble / 600 totales**
  (`LOCOLOCO_CANDIDATE_LIMIT_PER_ITEM`, `LOCOLOCO_CANDIDATE_LIMIT_TOTAL`);
- hasta 40 reintentos de validación, pero cada reintento es mucho más barato;
- si un pool grande no encuentra una propuesta válida, se reintenta con el pool
  enfocado dentro del tiempo restante en lugar de declarar inviable antes de
  tiempo.

El aceptar una alternativa sigue revalidando la planta completa en la API
(`apps/api/src/locoloco_api/routers/alternatives.py`), por lo que la garantía
final no depende del camino rápido del solver.

## 2. Cuotas gratuitas relevantes

| Proveedor        | Cuota relevante                                                                  | Uso en este proyecto             |
| ---------------- | -------------------------------------------------------------------------------- | -------------------------------- |
| **Render Free**  | Web 0,1 CPU / 512 MB, 750 h/mes, duerme tras 15 min sin tráfico, sin worker gratis | API + worker en un solo servicio |
| **Vercel Hobby** | Estático, 100 GB de transferencia, TLS y rewrites                                | Angular y proxy `/api/*`         |
| **Neon Free**    | 1 GB por proyecto, 100 CU-horas/mes, autosuspend, sin backups                    | PostgreSQL                       |

Las cuotas pueden cambiar. Antes de publicar, revisar las páginas oficiales de
Render, Vercel y Neon. No se activa facturación ni se contrata ningún recurso.

## 3. Rendimiento medido a 0,1 CPU / 512 MB

Benchmark real del solver dentro de un contenedor con `--cpus=0.1 --memory=512m`.
Datos completos en `docs/evidence/render/benchmark-before.json`,
`benchmark-after.json` y `service-benchmark.json`. Reproducción:

```bash
docker run --rm --cpus=0.1 --memory=512m \
  -e LOCOLOCO_BENCH_ROOT=/app \
  -v "$PWD/scripts/render_benchmark.py:/tmp/render_benchmark.py:ro" \
  -v "$PWD/docs/evidence/render:/app/docs/evidence/render" \
  <imagen> /app/.venv/bin/python /tmp/render_benchmark.py --label after
```

### 3.1 Antes / después (3 alternativas salvo swap de 1)

| Vivienda | Caso                        | Antes                 | Después                    | Objetivo | Resultado |
| -------- | --------------------------- | --------------------- | -------------------------- | -------: | --------- |
| Moderna  | Redistribución salón        | 30,10 s, parcial, 2/3 | **13,70 s, completa, 3/3** |  < 30 s | ✅        |
| Moderna  | Redistribución cocina       | 39,30 s, parcial, 3/3 | **14,30 s, completa, 3/3** |  < 30 s | ✅        |
| Moderna  | Redistribución dormitorio 1 | 29,90 s, completa     | **5,30 s, completa**       |  < 30 s | ✅        |
| Moderna  | Redistribución baño 1       | 31,99 s, completa     | **6,00 s, completa**       |  < 30 s | ✅        |
| Moderna  | Swap dormitorios 2 ↔ 3 (1)  | 63,11 s, TIMEOUT, 0   | **16,30 s, completa, 1/1** |  < 60 s | ✅        |
| Moderna  | Swap dormitorios 2 ↔ 3 (3)  | 62,00 s, TIMEOUT, 0   | **23,90 s, completa, 3/3** |  < 60 s | ✅        |
| Clásica  | Redistribución salón        | 32,40 s, completa     | **14,00 s, completa**      |  < 30 s | ✅        |
| Clásica  | Redistribución cocina       | 27,10 s, completa     | **5,80 s, completa**       |  < 30 s | ✅        |
| Clásica  | Redistribución dormitorio 1 | 25,30 s, completa     | **4,30 s, completa**       |  < 30 s | ✅        |
| Clásica  | Redistribución baño 1       | 23,70 s, completa     | **2,80 s, completa**       |  < 30 s | ✅        |
| Clásica  | Swap dormitorios 1 ↔ 2 (1)  | 11,19 s, completa     | **5,90 s, completa**       |  < 60 s | ✅        |
| Clásica  | Swap dormitorios 1 ↔ 2 (3)  | 26,81 s, completa     | **7,20 s, completa**       |  < 60 s | ✅        |

### 3.2 Servicio combinado real (API + worker + PostgreSQL)

El contenedor completo se limitó a 0,1 CPU / 512 MB y se midieron jobs reales a
través de la API:

| Vivienda | Caso                   | Alternativas | Tiempo extremo a extremo | Memoria   | Resultado |
| -------- | ---------------------- | -----------: | -----------------------: | --------: | --------- |
| Moderna  | Redistribución salón   |            3 |              **24,20 s** | 207,9 MiB | ✅        |
| Moderna  | Swap dormitorios 2 ↔ 3 |            3 |              **32,92 s** | 207,9 MiB | ✅        |
| Clásica  | Redistribución salón   |            3 |              **23,17 s** | 208,0 MiB | ✅        |
| Clásica  | Swap dormitorios 1 ↔ 2 |            3 |              **15,69 s** | 208,3 MiB | ✅        |

- **Consumo máximo del solver aislado:** 136,9 MiB.
- **Consumo máximo del servicio combinado:** ~208 MiB de 512 MiB.
- **Arranque en frío:** ~50–60 s hasta que `/health` responde con 0,1 CPU.
  Render apaga el servicio tras 15 min sin tráfico; el primer job tras la pausa
  puede tardar ese arranque adicional.
- El solver devuelve entre 1 y 3 alternativas válidas. Si el tiempo se agota,
  devuelve las que haya completado y la UI lo muestra como `timeout`, no como
  inviable.

## 4. Qué se ha adaptado en el repositorio

### 4.1 Un único servicio Python en Render

- `render.yaml` define un web service Docker `free`, con health check `/health`,
  región Frankfurt, TLS automático y auto-deploy desactivado.
- `scripts/render_start.sh` ejecuta `alembic upgrade head` con reintentos para
  tolerar el arranque en frío de Neon y después
  `python -m locoloco_api.supervisor`.
- `infra/docker/python.Dockerfile` instala las dependencias con `uv`, copia
  datos, migraciones y scripts, y ejecuta como usuario sin privilegios.
- El despliegue se define únicamente en `render.yaml` y el Dockerfile.

### 4.2 Límites de uso

- Una optimización activa por sesión (`LOCOLOCO_DEMO_MAX_ACTIVE_JOBS=1`).
- Cola global máxima de 2 jobs (`LOCOLOCO_DEMO_GLOBAL_QUEUE_LIMIT=2`).
- 20 creaciones de job por sesión/hora (`LOCOLOCO_DEMO_JOBS_PER_HOUR=20`).
- `maxSolveSeconds` por defecto 60 y máximo 60; el benchmark de rendimiento
  usa 30 s para redistribuciones y 60 s para swaps.
- Un solo worker y una sola instancia; la cola se serializa.
- Tokens de sesión opacos de 20–128 caracteres; token inválido o ausente → `401`.
- Respuestas de límite → `429`; cupo de sesiones demo lleno → `503`.

### 4.3 Sesiones demo sin registro

- Angular genera un token aleatorio en `localStorage` y lo envía como
  `X-Demo-Session`.
- La API deriva un `owner_id` UUIDv5 opaco y clona una vez el proyecto de
  ejemplo sembrado para esa sesión.
- La plantilla tiene `owner_id = NULL` y no es accesible desde una sesión demo.
- `POST /projects` y la importación de planos están bloqueados en demo; solo el
  token de administración puede sembrar/importar.
- La limpieza del worker borra clones con más de 24 h de inactividad, pero
  **nunca** plantillas ni sesiones con jobs `queued`/`running`.
- Hay un cupo de 200 clones demo (`LOCOLOCO_DEMO_MAX_SESSIONS`).

### 4.4 Migración y seed

- `migrations/versions/f7a8b9c0d1e2_demo_owner_index.py` añade el índice de
  `projects.owner_id`.
- `scripts/seed_example_project.py` es idempotente y envía `X-Admin-Token` si
  `LOCOLOCO_ADMIN_TOKEN` o `LOCOLOCO_DEMO_ADMIN_TOKEN` está definido.

## 5. Variables de entorno

Partir de `.env.production.example`. En Render, las variables marcadas
`sync: false` se introducen en el dashboard y no se guardan en Git.

| Variable                                      | Producción                             |
| --------------------------------------------- | -------------------------------------- |
| `LOCOLOCO_ENVIRONMENT`                        | `production`                           |
| `LOCOLOCO_DATABASE_URL`                       | Neon, con `?sslmode=require`           |
| `LOCOLOCO_CORS_ORIGINS`                       | `https://<proyecto>.vercel.app`        |
| `LOCOLOCO_DEMO_MODE`                          | `true`                                 |
| `LOCOLOCO_DEMO_ADMIN_TOKEN`                   | valor largo aleatorio; solo seed/admin |
| `LOCOLOCO_DEMO_MAX_ACTIVE_JOBS`               | `1`                                    |
| `LOCOLOCO_DEMO_GLOBAL_QUEUE_LIMIT`            | `2`                                    |
| `LOCOLOCO_DEMO_JOBS_PER_HOUR`                 | `20`                                   |
| `LOCOLOCO_DEMO_MAX_SESSIONS`                  | `200`                                  |
| `LOCOLOCO_DEMO_CLEANUP_TTL_HOURS`             | `24`                                   |
| `LOCOLOCO_DEMO_CLEANUP_INTERVAL_SECONDS`      | `3600`                                 |
| `LOCOLOCO_DEFAULT_SOLVE_SECONDS`              | `60`                                   |
| `LOCOLOCO_MAX_SOLVE_SECONDS`                  | `60`                                   |
| `LOCOLOCO_CANDIDATE_LIMIT_PER_ITEM`           | `30`                                   |
| `LOCOLOCO_CANDIDATE_LIMIT_TOTAL`              | `600`                                  |
| `LOCOLOCO_WORKER_POLL_SECONDS`                | `1`                                    |
| `LOCOLOCO_WORKER_MAX_ATTEMPTS`                | `2`                                    |
| `LOCOLOCO_WORKER_HARD_TIMEOUT_MARGIN_SECONDS` | `20`                                   |

Render inyecta `PORT`; el supervisor lo respeta. No se incluye ningún secreto
real en el repositorio. `.env.production` está ignorado por Git.

## 6. Despliegue paso a paso

### 6.1 Neon

1. Crear un proyecto Neon Free en la misma región que Render (Frankfurt).
2. Copiar la cadena **pooled** de conexión.
3. Añadir `?sslmode=require` si no viene incluido.
4. No ejecutar migraciones a mano: `render_start.sh` las aplica al arrancar.

### 6.2 Render

1. Crear una cuenta en Render y conectar el repositorio.
2. Crear un **Blueprint** desde `render.yaml`, o un web service Docker manual
   con:
   - Dockerfile: `infra/docker/python.Dockerfile`
   - Docker context: `.`
   - Docker command: `sh /app/scripts/render_start.sh`
   - Health check: `/health`
   - Plan: `Free`
3. Definir en el dashboard:
   - `LOCOLOCO_DATABASE_URL` (Neon pooled, `sslmode=require`)
   - `LOCOLOCO_CORS_ORIGINS` (dominio final de Vercel)
   - `LOCOLOCO_DEMO_ADMIN_TOKEN` (aleatorio, largo)
4. Desplegar. El primer arranque tarda ~50–60 s por el límite de CPU. El health
   check debe pasar y `https://<servicio>.onrender.com/health` debe devolver
   `{"status":"ok"}`.
5. Sembrar las viviendas una sola vez desde una máquina local:

```bash
LOCOLOCO_API_URL=https://<servicio>.onrender.com/api/v1 \
LOCOLOCO_ADMIN_TOKEN=<token> \
python scripts/seed_example_project.py
```

El seed es idempotente: crea el proyecto/planos si faltan o añade una versión
solo si cambió el hash. No ejecutarlo desde el navegador.

### 6.3 Vercel

1. Importar el repositorio en Vercel Hobby.
2. `vercel.json` ya define la build de Angular, el rewrite `/api/:path*` y las
   cabeceras de seguridad.
3. Cambiar `https://locoloco.onrender.com` en `vercel.json` por el dominio real
   del servicio Render si el nombre no es `locoloco`.
4. Desplegar. Vercel sirve HTTPS y el rewrite conserva `/api/v1/*` y
   `X-Demo-Session`.
5. Añadir el dominio de producción de Vercel a `LOCOLOCO_CORS_ORIGINS` y
   redesplegar Render si cambió.

Si se usa un dominio de preview distinto, añadirlo a CORS o usar el dominio
estable de producción. No se usa `*` como origen.

### 6.4 Comprobación posterior

```bash
curl -fsS https://<servicio>.onrender.com/health
curl -fsS https://<servicio>.onrender.com/ready
curl -fsS https://<proyecto>.vercel.app/ | head
```

En el navegador:

1. Abrir la app; debe aparecer `Viviendas de ejemplo`.
2. Generar una redistribución pequeña y comprobar que el job termina.
3. Abrir una ventana privada: debe tener su propio clon y sus propios jobs.
4. Borrar `localStorage`: vuelve al estado inicial.
5. Intentar `POST /projects` sin token de administración: `403`.
6. Intentar dos jobs simultáneos en la misma sesión: el segundo debe ser `429`.
7. Pedir 3 alternativas en el salón moderno y en el swap moderno: deben
   terminar dentro de 30 s y 60 s respectivamente.

## 7. HTTPS, CORS y rewrites

- **Render**: TLS automático en `*.onrender.com`; health check `/health`.
- **Vercel**: TLS automático; rewrite `/api/:path*` hacia Render. Las cabeceras
  HSTS, `nosniff`, `X-Frame-Options` y `Referrer-Policy` están en `vercel.json`.
- **CORS**: solo el origen configurado recibe `Access-Control-Allow-Origin`.
  Se probó el preflight con `X-Demo-Session` y se rechazó `evil.example`. No se
  usa `*` ni `allow_credentials`.
- **Cold start**: Render duerme el servicio a los 15 min. El primer job tras la
  pausa incluye el arranque (~50–60 s). No afecta a la corrección, solo a la
  latencia percibida.

## 8. Coste mensual

| Componente            | Plan                          |       Coste |
| --------------------- | ----------------------------- | ----------: |
| Frontend Angular      | Vercel Hobby                  |         0 € |
| PostgreSQL            | Neon Free                     |         0 € |
| API + worker + HTTPS  | Render Free                   |         0 € |
| Dominio               | `onrender.com` / `vercel.app` |         0 € |
| **Total obligatorio** |                               | **0 €/mes** |

Un dominio propio es opcional y no forma parte del coste 0 €.

## 9. Limitaciones y riesgos

1. **Render Free duerme a los 15 min**: el primer acceso puede tardar ~50–60 s.
   Es aceptable para un portfolio, pero no para uso intensivo.
2. **0,1 CPU y 512 MB**: el servicio combinado usa ~208 MiB y cumple los
   objetivos, pero no hay margen para ejecutar dos jobs en paralelo. La cola
   global de 2 y un worker único son deliberados.
3. **Sin worker gratuito separado**: API y worker comparten contenedor. Si el
   contenedor cae, Render lo reinicia y los jobs `queued`/`running` se recuperan
   con `recover_stale`.
4. **Neon Free no incluye backups**: exportar un dump periódicamente. Neon
   puede autosuspender la base; el primer acceso tras la pausa tiene latencia.
5. **Rate limit en memoria**: válido para una sola instancia. Si se escala la
   API, moverlo a PostgreSQL o a un almacén compartido.
6. **Timeout como estado**: el backend expone `errorCode=TIMEOUT` frente a
   `INFEASIBLE`; la UI lo muestra como fase `timeout`. El `status` del job sigue
   siendo `succeeded` con `resultStatus=infeasible`; corregirlo a `failed`
   requiere un cambio de contrato/UI.
7. **Sin backups ni disco persistente**: Render Free usa disco efímero. No se
   guardan archivos locales; todo lo importante está en Neon.
8. **Cuotas gratuitas cambiantes**: revisar Render/Vercel/Neon antes de publicar.
9. **No se ha desplegado ni hecho commit/push**: este documento es el plan y la
   preparación, no una publicación real.
