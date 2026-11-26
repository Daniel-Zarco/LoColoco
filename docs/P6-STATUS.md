# Estado de P6 — Integración UI, API y worker

| Campo | Valor |
|---|---|
| Fecha | 2026-10-27 |
| Estado | Completado para el alcance P6 |
| Alcance | Carga API/demo, guardado versionado, jobs asíncronos, alternativas, comparación, aceptación, swap, export e historial |
| Dependencias | P0–P5, contratos REST existentes y renombrado de `docs/RENAMING.md` |
| P7/P8 | P7 completado posteriormente; P8 no implementado |

## 1. Flujo funcional

1. La aplicación carga `GET /api/v1/meta` y los proyectos disponibles.
2. Selecciona el proyecto y plano más recientes con versión cabeza, o activa un **modo demo local identificado** si la API no tiene planos o no responde.
3. Carga el documento canónico de `GET /api/v1/plan-versions/{id}` y permite editarlo con el editor P5.
4. El guardado envía el plano completo a `POST /plans/{planId}/versions` con `baseVersionId`; el servidor valida y crea una versión hija inmutable.
5. Las versiones históricas se abren en solo lectura; un `409` conserva los cambios locales y ofrece recargar la cabeza.
6. La generación guarda cambios pendientes, crea el job con `POST /redistributions`, hace polling con backoff y permite cancelar.
7. El resultado muestra hasta tres alternativas con scoring 35/30/25/10, movimientos, validación, diagnósticos y comparación SVG original/propuesta.
8. La aceptación llama a `POST /alternatives/{id}/accept`, revalida en servidor y carga la nueva versión cabeza en el editor.
9. El editor exporta la versión actual mediante `GET /plan-versions/{id}/export`.
10. El modo `swap` solo se habilita con exactamente dos habitaciones y se ejecuta con el worker y el solver existentes.

## 2. Cambios principales

- Cliente HTTP tipado para proyectos, planes, versiones, exportación, jobs, cancelación, alternativas y aceptación.
- Estado de espacio de trabajo con proyectos, planes, historial, versión activa, modo demo/API y errores RFC 7807.
- Guardado de versiones hijas, detección de versión obsoleta, historial y lectura de versiones históricas en solo lectura.
- Protección de cambios locales con confirmación antes de cambiar proyecto/plano/versión/demo o aceptar, y aviso `beforeunload` al recargar.
- Diálogo accesible de generación con alcance, bloqueos, modo, alternativas, diversidad, tiempo y umbrales avanzados.
- Polling cancelable, reintentos de polling, timeout, error, cancelación, resultado parcial e infactibilidad con diagnósticos.
- Comparador visual de planos y diff de movimientos; aceptación de alternativa con actualización del editor.
- Proxy `/api/v1` para desarrollo Angular y nginx, conservando `/api/health`.
- Respuesta de alternativa ampliada con `proposedSnapshot` para la previsualización sin nuevas llamadas.

## 3. Contratos y compatibilidad

- No se han modificado los contratos canónicos del plano, IDs, tablas ni endpoints existentes.
- `AlternativeResponse` añade `proposedSnapshot`; el resto de campos se mantiene.
- La validación de esquema y geometría sigue siendo autoridad exclusiva del servidor.
- El modo demo no persiste hasta pulsar **Publicar demo en API**; el badge y el aviso lo identifican.
- Se mantienen las excepciones del renombrado: credenciales/volumen PostgreSQL, fallback `SPACEMIND_*`, migración histórica y nombres externos.

## 4. Validaciones ejecutadas

| Comprobación | Resultado |
|---|---|
| Angular | **82 tests passed** |
| Cobertura Angular | 82,01 % statements, 80,91 % líneas, 70,80 % ramas |
| ESLint / Prettier / TypeScript | OK |
| Build Angular | OK |
| Python | **115 tests passed** |
| Cobertura Python | 91 % |
| Ruff / formato / mypy | OK |
| Contratos / OpenAPI | OK; `proposedSnapshot` verificado |
| Swap API → worker | Test de integración con dos dormitorios y movimientos `swap` |
| Docker Compose | `db`, `api`, `web`, `worker` sanos; migración correcta |
| Proxy nginx `/api/v1` y `/api/health` | 200 |
| Flujo navegador real | Proyecto API → selección de dos dormitorios → swap → job → 2 alternativas → comparación → aceptación → versión v2 |
| Responsive | 390 × 844 sin overflow horizontal; modal y barra adaptados |
| Capturas | Comparador de alternativas y vista móvil revisadas visualmente |

## 5. Revisión final P6

- La respuesta `proposedSnapshot` se contrasta por hash canónico con el snapshot persistido en PostgreSQL.
- La aceptación se prueba con un cuerpo manipulado por el cliente: la API ignora el cuerpo y revalida el snapshot persistido; un snapshot inválido sigue devolviendo `422`.
- La versión hija aceptada conserva el hash canónico del snapshot validado.
- Cambiar de proyecto, plano, versión, demo, recargar o aceptar exige confirmación si hay cambios locales.
- `beforeunload` bloquea recarga/cierre con cambios pendientes o una generación en curso.
- Un fallo al cargar otro proyecto o al publicar el demo conserva selección, modo y editor anteriores.
- Un `409` al aceptar mantiene las alternativas y permite reintentar o iniciar otra generación.
- Timeout, cancelación, resultados parciales, infactibilidad y pérdida de conexión tienen estados recuperables; tras agotar reintentos de polling se ofrece **Reintentar conexión**.
- `swap` exige exactamente dos habitaciones en UI y backend; el backend rechaza una o tres habitaciones y fuerza `keepItemsInRoom = false`.
- El intercambio es bidireccional y completo: todos los muebles no bloqueados de A terminan en B y viceversa. Si no es viable, se devuelve `infeasible` sin alternativas parciales.
- Se añadieron tests de snapshot, cuerpo de aceptación manipulado, guardas de navegación, `beforeunload`, conflicto de aceptación, timeout, red, reintento y swap.

## 6. Limitaciones no bloqueantes

- Playwright está integrado en P7 con un stack aislado; el flujo de navegador se valida con Chrome headless, axe y E2E.
- El modo demo local no se persiste hasta publicarlo; es deliberado para no crear proyectos sin confirmación.
- La UI no incorpora todavía importación manual de archivos JSON; usa proyectos/planos existentes o publica el demo.
- El historial muestra versiones del plano, no un listado global de redistribuciones anteriores.
- Un diálogo gestiona una generación activa; no hay cola de varias generaciones desde la misma vista.
- Se mantiene polling HTTP; SSE/WebSocket sigue fuera del MVP.
- La base de desarrollo se limpió en M1; los proyectos E2E se ejecutan en un stack aislado y no se persisten en desarrollo.
- P7 completó endurecimiento, E2E, rendimiento, accesibilidad y seguridad básica; P8 no se implementó.

## 7. Bloqueantes

Ninguno. El flujo P6 está operativo con API, worker y PostgreSQL reales.
