# Estado de P7 — Endurecimiento del MVP

| Campo | Valor |
|---|---|
| Fecha | 2026-10-27 |
| Estado | Completado para el alcance P7 solicitado |
| Alcance | E2E, rendimiento, accesibilidad, responsive, seguridad, dependencias, Docker limpio y documentación |
| Dependencias | P0–P6 |
| P8 | No implementado |

## 1. Resultado

El MVP queda preparado para demostraciones locales sobre Docker Compose. La suite E2E cubre el flujo completo y los principales escenarios de fallo; la API, el solver y el editor tienen métricas reproducibles; y el arranque desde un volumen limpio fue validado con migraciones, integridad y jobs reales.

## 2. Pruebas E2E

Suite Playwright en `e2e/`, ejecutada contra una instalación Docker aislada desde volumen vacío:

| Escenario | Resultado |
|---|---|
| Cargar plano, editar, guardar, seleccionar dos habitaciones, swap, generar, comparar y aceptar | OK; versiones v1 → v2 → v3 |
| Conflicto `409` al guardar y recarga de cabeza | OK; conserva cambios y recupera historial |
| Protección de cambios al cambiar de proyecto | OK; cancelar conserva, aceptar descarta |
| Estado de carga durante bootstrap | OK |
| Responsive 390 × 844 y selección por teclado | OK; sin overflow horizontal |
| Cabeceras nginx y CORS negativo | OK |
| Axe WCAG A/AA en editor y diálogo | 0 violaciones |
| Cancelación desde la UI | OK |
| Pérdida de conexión durante polling y reintento | OK; recupera alternativas |

Resultado final: **9/9 E2E passed** en **20,7 s** sobre el stack limpio.

## 3. Rendimiento

Mediciones locales sobre Docker Compose, 25 iteraciones por endpoint y 3 ejecuciones del solver:

| Caso | p50 | p95 | Máximo | Límite |
|---|---:|---:|---:|---:|
| API `/meta` | 2,10 ms | 2,51 ms | 2,65 ms | < 300 ms |
| API `/projects` | 2,63 ms | 3,28 ms | 3,65 ms | < 300 ms |
| API detalle de plano | 4,04 ms | 4,68 ms | 4,88 ms | < 300 ms |
| API documento de versión | 7,93 ms | 9,56 ms | 9,81 ms | < 300 ms |
| Solver 8 habitaciones / 2 dormitorios / swap / 3 alternativas | 4 720 ms | 4 784 ms | 4 784 ms | p95 ≤ 60 s |
| Editor listo desde navegación | — | 130 ms | 130 ms | Objetivo local < 1 s |
| Apertura del diálogo de generación | — | 230 ms | 230 ms | Objetivo local < 1 s |

El solver devolvió 3 alternativas válidas y estado `complete` en las 3 ejecuciones. Las métricas son locales, sin throttling de CPU y no sustituyen una prueba de carga distribuida.

## 4. Accesibilidad y responsive

- Axe WCAG A/AA: **0 violaciones** en editor y diálogo.
- Selección de habitaciones por teclado con `Enter` verificada en E2E.
- Foco gestionado en diálogo, `aria-modal`, labels, estados `aria-pressed` y cierre con Escape.
- Sin overflow horizontal a 390 × 844.
- Se eliminó un `aria-label` de tarjetas de habitación que no incluía el texto visible completo y generaba `label-content-name-mismatch`.

## 5. Seguridad y dependencias

- Cabeceras nginx verificadas: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
- CORS negativo verificado con origen externo no permitido.
- API local sin autenticación por decisión del MVP; contenedores publicados en `127.0.0.1`.
- `npm audit`: **0 vulnerabilidades**.
- `pip-audit`: **0 vulnerabilidades conocidas** tras actualizar `pytest` 8.4.2 → 9.1.1.
- Sin secretos reales en el repositorio; `.env.example` mantiene valores locales de ejemplo.

## 6. Docker, migraciones e integridad

- Instalación limpia en proyecto Compose aislado, volumen nuevo y puertos temporales.
- Migración aplicada hasta `b1e2f3a4c5d6`.
- Tras E2E: 9 proyectos, 9 planos, 12 versiones, 2 redistribuciones y 3 alternativas de prueba.
- Sin claves foráneas sin validar.
- Sin versiones, alternativas ni movimientos huérfanos.
- 5 triggers de inmutabilidad usando `locoloco_reject_mutation`.
- El stack limpio se eliminó después de la validación.

## 7. Defectos corregidos

- **Carrera lectura-tras-escritura:** los endpoints de escritura respondían antes del commit de sesión. Un guardado seguido de `GET /versions` podía no ver la versión nueva y marcarla como histórica. Se añadió commit explícito antes de responder en proyectos, importación, guardado, jobs, cancelación y aceptación.
- **Selectores tras descarte cancelado:** un `<select>` podía quedar mostrando el destino aunque la guarda hubiera cancelado la navegación. Ahora se restaura el valor activo.
- **Accesibilidad:** tarjetas de habitación con nombre accesible incoherente.
- **Dependencias:** `pytest` vulnerable actualizado a 9.1.1.

## 8. Validaciones ejecutadas

| Comprobación | Resultado |
|---|---|
| Angular unitarias | **83 tests passed** |
| Cobertura Angular | **84,62 % statements**, **83,99 % líneas**, **73,46 % ramas** |
| Python | **115 tests passed**, cobertura **91 %** |
| E2E Playwright | **9 passed** |
| Contratos/OpenAPI | OK |
| Ruff / formato / mypy | OK |
| ESLint / Prettier / TypeScript / typecheck E2E | OK |
| Build Angular | OK |
| Docker principal y limpio | OK |
| Accesibilidad axe | 0 violaciones A/AA |
| Auditorías de dependencias | 0 vulnerabilidades conocidas |

## 9. Limitaciones

- i18n externalizada no implementada; la interfaz sigue en español con `lang="es"` y textos en plantillas.
- Axe no sustituye pruebas con lectores de pantalla reales; no se ejecutaron NVDA/VoiceOver.
- Rendimiento medido en un único equipo local; no hay prueba de carga concurrente ni soak test.
- El E2E requiere Docker Compose en ejecución y Chrome instalado (`channel: chrome`).
- La API no tiene autenticación por alcance del MVP local.
- Se mantiene polling HTTP, una generación activa por diálogo y la limitación de importación DXF/PDF a P8.

## 10. Conclusión

**El MVP está listo para demostraciones locales controladas.** Las rutas críticas, errores, accesibilidad, seguridad básica, rendimiento e instalación limpia están verificados. Las limitaciones restantes son explícitas y no afectan al flujo funcional del MVP; P8 no forma parte de este cierre.
