# Estado de P4 — API y persistencia asíncrona

| Campo | Valor |
|---|---|
| Fecha | 2026-10-27 |
| Estado | Completado para el alcance P4 |
| Alcance | FastAPI, PostgreSQL/JSONB, jobs asíncronos, worker, cancelación, reintentos y aceptación versionada |
| P5 | Editor visual posterior; ver `P5-STATUS.md` |

## 1. Frontera P3 / P4 / P5

| Capacidad | P3 | P4 | P5 |
|---|---|---|---|
| Candidatos, CP-SAT, scoring y alternativas | Sí | Reutiliza | — |
| Endpoints de generación | No | Sí | Cliente |
| Persistencia de jobs y resultados | No | Sí | Consulta |
| Worker, cola, heartbeat y reintentos | No | Sí | Progreso |
| Cancelación y recuperación tras reinicio | No | Sí | Acción UI |
| Aceptación y versión hija | No | Sí | Comparación/aceptación |
| Editor SVG, visor y editor visual | No | No | Sí |

La API no ejecuta el solver. Solo valida, crea `redistribution` + `job` y responde `202`. El worker reclama el job y ejecuta el solver en un subproceso independiente.

## 2. Persistencia

Migración `c1663cd2fc6b` añade:

- `redistributions`: versión base, modo, habitaciones, opciones, estado de resultado, error, idempotencia, hash de petición y marcas temporales.
- `jobs`: tipo, referencia, estado, progreso, intentos, disponibilidad, lock, heartbeat y último error.
- `alternatives`: rank, score, desglose, estado, snapshot propuesto, informe de validación y estadísticas del solver.
- `alternative_moves`: mueble, tipo de movimiento, habitaciones de origen/destino, poses y snapshot de bloqueo.

Migración `59f0a3377eb4` añade `request_hash` con validación de longitud. Incluye índices para cola (`available_at WHERE status='queued'`), redistribuciones por versión, alternativas por rank y una restricción única parcial para `Idempotency-Key`.

### Idempotencia

- El hash se calcula sobre el contenido relevante ya normalizado: versión, modo, habitaciones canónicas ordenadas, bloqueos ordenados y opciones efectivas con rotaciones ordenadas.
- El mismo contenido con distinto orden de claves o arrays devuelve el mismo `jobId` y `redistributionId` sin insertar otra fila.
- El mismo `Idempotency-Key` con contenido diferente devuelve `409 CONFLICT` con `issues[0].code = IDEMPOTENCY_KEY_REUSED`.
- La creación usa `pg_advisory_xact_lock` sobre la clave y mantiene el índice único parcial como barrera adicional.

## 3. API

Endpoints implementados bajo `/api/v1`:

| Método | Ruta | Resultado |
|---|---|---|
| POST | `/redistributions` | `202` con `jobId`, `redistributionId`, estado y `pollAfterMs` |
| GET | `/redistributions/{id}` | Estado, opciones, progreso, resultado y diagnóstico |
| POST | `/redistributions/{id}/cancel` | `202`; cancela queued/running |
| GET | `/redistributions/{id}/alternatives` | Alternativas cuando el job terminó |
| GET | `/alternatives/{id}` | Detalle, movimientos, score y validación |
| POST | `/alternatives/{id}/accept` | `201` con la versión hija inmutable |

- `roomIds` y `lockedFurnitureIds` aceptan IDs canónicos o UUID persistidos.
- `options.alternatives` se limita a `1..3`; `profile` solo admite `balanced`.
- Los límites de plan y el tiempo máximo de resolución se validan contra la configuración.
- Los errores usan el formato RFC 7807 existente.
- No hay autenticación: un único usuario local, por alcance del MVP.

## 4. Worker y cola

- Reclamación atómica con `SELECT … FOR UPDATE SKIP LOCKED`.
- Un worker procesa un job cada vez; la concurrencia se escala con réplicas del worker.
- Heartbeat cada 5 s y recuperación de jobs `running` con lock caducado a los 30 s.
- Intentos máximos: 2. Los fallos transitorios se reprograman con backoff; `INFEASIBLE` no se reintenta.
- El solver se ejecuta en subproceso con tope duro `maxSolveSeconds + 30 s`.
- La cancelación se detecta durante el subproceso, que se termina y no publica resultados.
- El cierre ordenado del worker devuelve el job a `queued` con `WORKER_STOPPED`.
- La transición final (`job`, `redistribution`, `alternatives`, `alternative_moves`) se confirma en una sola transacción.
- Si el worker cae, el job queda `running` hasta la recuperación por heartbeat; no se duplican alternativas por la transición atómica y la restricción única de rank.

## 5. Aceptación y versionado

Antes de aceptar:

1. La alternativa debe estar `proposed`.
2. El job debe estar `succeeded` y el resultado `complete` o `partial`.
3. Se bloquea la fila del plano y se comprueba que la versión base siga siendo la cabeza; si no, `409`.
4. Se compara el hash estructural contra la versión base.
5. Se revalida con el validador geométrico P2, incluidos bloqueados, contención, solapes, puertas, pasillos y circulación.
6. Solo entonces se crea la versión hija y se marca la alternativa `accepted`, en la misma transacción.

## 6. Estados y errores

- Job: `queued → running → succeeded | failed | cancelled`.
- Resultado: `complete`, `partial`, `infeasible`.
- Códigos expuestos: `PARTIAL_RESULT`, `INFEASIBLE`, `TIMEOUT`, `CANCELLED`, `INTERNAL`, `CATALOG_INVALID`, `INVALID_JOB`, `CONFLICT`, `NOT_FOUND`, `VALIDATION_ERROR`, `SCOPE_EXCEEDED`.
- El detalle de infactibilidad conserva el motivo del solver y sus diagnósticos accionables.

## 7. Validaciones ejecutadas

| Comprobación | Resultado |
|---|---|
| `uv run ruff check .` | OK, 86 archivos |
| `uv run ruff format --check .` | OK |
| `uv run mypy` | OK, 44 archivos |
| `uv run pytest --cov` | **111 passed**, 91 % total |
| Cobertura P4 | API redistribuciones 86 %, alternativas 89 %, schemas 96 %, jobs 85 %, repositorios 90 %, worker 82 %, runner 87 % |
| `scripts/generate_contracts.py --check` | OK |
| OpenAPI P4 | Rutas de generación, estado, cancelación, alternativas y aceptación presentes |
| Docker build/up | API, worker y migrate sanos |
| `/health`, `/ready`, proxy `/api/health` | 200 |
| Ciclo real en Docker | `202` → worker → 2 alternativas → aceptación → versión 2 |
| Idempotencia en Docker | Misma clave y contenido reordenado → mismo job; contenido distinto → `409` |

Los tests de integración cubren ciclo completo, idempotencia con distinto orden JSON, conflicto por misma clave y contenido distinto, concurrencia de la misma clave, concurrencia de workers, recuperación de jobs obsoletos, reintentos, cancelación queued/running, timeout duro, error de catálogo, reinicio ordenado, infactibilidad, resultado parcial, revalidación al aceptar, versión obsoleta y los límites de API.

## 8. Limitaciones no bloqueantes

- Los registros históricos anteriores a `request_hash` no pueden verificar contenido y se tratan como conflicto si se reutiliza su clave.
- Un worker procesa un job por iteración; el paralelismo requiere varias réplicas.
- Un timeout duro del subproceso marca el job `failed` con `TIMEOUT`; el timeout interno de CP-SAT con soluciones se publica como `partial`.
- `GET /redistributions/{id}/alternatives` devuelve `409` mientras el job sigue en curso.
- Los bloqueos adicionales de la petición se aplican al snapshot propuesto y al snapshot de movimientos.
- Sin SSE/WebSocket: la consulta es por polling, como define el MVP.
- El editor visual se implementó posteriormente en P5; la integración de generación y aceptación desde la UI queda pendiente.
- El benchmark p95 con el plano de 50 móviles queda para P7.

## 9. Estado

P4 queda **completado para el alcance de API, persistencia, worker y aceptación**. El editor visual se implementó posteriormente en P5; no se añadieron funcionalidades de IA.
