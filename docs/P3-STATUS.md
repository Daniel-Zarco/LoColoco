# Estado de P3 — Solver y alternativas

| Campo | Valor |
|---|---|
| Fecha | 2026-10-26 |
| Estado | Completado para el alcance P3 |
| Alcance | Librería independiente: candidatos, CP-SAT, scoring fijo, alternativas, diversidad, validación y diagnósticos |
| P4 | Completado posteriormente; ver `P4-STATUS.md` |
| P6 / P7 | Swap de producto/export y endurecimiento pendientes |

## 1. Frontera P3 / P4

| Capacidad | P3 | P4 |
|---|---|---|
| Generación de candidatos y grafo de conflictos | Sí | — |
| CP-SAT, scoring 35/30/25/10 y hasta 3 alternativas | Sí | — |
| Diversidad geométrica configurable | Sí | — |
| Validación independiente con el motor P2 | Sí | Revalidación al aceptar |
| Diagnóstico de infactibilidad y timeout | Sí | Exposición HTTP y persistencia |
| API REST de generación | No | Sí |
| Jobs asíncronos, cola, worker, cancelación y reintentos | No | Sí |
| PostgreSQL/JSONB y snapshot de alternativas | No | Sí |
| Aceptar alternativa y crear versión hija | No | Sí |
| Autenticación | No | No (MVP local) |

El solver es una librería pura: recibe un `PlanDocument` y un `SolverOptions`, y devuelve `SolverResult` en memoria. No conoce FastAPI, PostgreSQL, jobs ni HTTP.

P3 incluye el soporte de solver para `swap` en dos habitaciones: candidatos en ambas habitaciones, compatibilidad por `room_types` y capacidad de área. La experiencia de producto de swap, export e historial sigue en P6.

## 2. Implementado

- Modelo de candidatos con anclas original, pared, esquina, centro y rejilla; rotaciones 0/90/180/270, snap configurable y orden canónico.
- Filtros duros individuales: contención, obstáculos fijos y bloqueados, zona de puerta, altura, tipo de habitación y alcance.
- Muebles bloqueados convertidos en obstáculos fijos y excluidos de la generación de candidatos.
- Deduplicación y poda por mueble con estratificación espacial y reparto equilibrado entre habitaciones en `swap`.
- Poda global por calidad con reparto entre muebles y habitaciones; se informa `pruned_count` y se emite `SEARCH_PRUNED` si una búsqueda infactible o sin diversidad usó candidatos podados.
- Grafo de conflictos por habitación y muebles distintos, con descarte AABB y cálculo de solape poligonal.
- CP-SAT con una variable binaria por candidato, exactamente un candidato por mueble, conflictos por pares, capacidad en `swap`, cortes de diversidad, cortes para asignaciones inválidas, una semilla y un worker.
- Scoring determinista con pesos fijos 35 % circulación, 30 % espacio libre, 25 % funcionalidad y 10 % equilibrio visual.
- Hasta 3 alternativas ordenadas por puntuación y desempatadas por `id`, con deduplicación por umbral geométrico.
- Validación posterior obligatoria con `validate_plan_geometry`, comparación de hash estructural y comprobación de bloqueados contra el plano base.
- Movimientos `stay`, `move` y `swap`, desglose de puntuación, informe geométrico y diversidad respecto a propuestas previas.
- Deadline global configurable con reparto entre alternativas; timeout con resultado parcial si existe solución.
- Diagnósticos accionables para candidatos ausentes, infactibilidad, diversidad insuficiente, timeout, solución inválida y poda de búsqueda.

### 2.1 Scoring exacto

El evaluador recalcula el informe P2 y aplica estas fórmulas deterministas, con componentes en `[0, 100]` y total redondeado a un decimal:

- Circulación: `100 × (0,7 × media(min(1, passable_ratio/0,4)) + 0,3 × conectividad)`.
- Espacio libre: `min(100, media(free_ratio)/0,6 × 100) − penalización de clearances`, limitada a 20 puntos.
- Funcionalidad: `100 − min(60, violaciones blandas ponderadas / muebles móviles × 40)`; pesos 4 afinidad, 5 clearance y 8 ventana.
- Equilibrio visual: `0,7 × alineación a pared + 0,3 × equilibrio de área libre entre habitaciones`.
- Total: `0,35 × circulación + 0,30 × espacio libre + 0,25 × funcionalidad + 0,10 × equilibrio visual`.

La guía local de CP-SAT usa la misma ponderación sobre los componentes de cada candidato; la puntuación publicada se recalcula sobre el plano validado.

## 3. Criterios y verificaciones

| Criterio | Verificación |
|---|---|
| AC-03 bloqueados inamovibles | Tests de solver comparan habitación y pose en todas las alternativas |
| AC-04 estructura sin cambios | Hash estructural antes/después en cada alternativa |
| AC-05 hasta 3 propuestas válidas | Test con 3 alternativas completas y validadas |
| AC-06 validación obligatoria | Cada alternativa tiene `validation.valid = true` |
| AC-07 diversidad configurable | Test de distancia por pares y test de umbral inalcanzable con motivo |
| AC-08 scoring 35/30/25/10 | Test de pesos, rango 0–100 y suma ponderada |
| AC-11 determinismo sin timeout | Dos ejecuciones idénticas, excluyendo solo `elapsed_ms` |
| AC-12 infactibilidad accionable | Caso de conflicto conjunto y caso sin candidatos con sugerencias |
| AC-13 cobertura del núcleo | 92 % total; solver 80 %, candidatos 95 %, scoring 94 % |
| AC-26 umbral de diversidad | Umbral alto devuelve menos propuestas con `NO_DIVERSE_SOLUTIONS` |

El test de conflicto conjunto usa dos muebles que caben individualmente, confirma que el grafo encuentra solapes entre muebles distintos y comprueba que CP-SAT declara infactible la combinación. Así se separa el filtrado individual de la viabilidad conjunta.

## 4. Validaciones ejecutadas

| Comprobación | Resultado |
|---|---|
| `uv run ruff check .` | OK, 77 archivos |
| `uv run ruff format --check .` | OK |
| `uv run mypy` | OK, 39 archivos |
| `uv run pytest --cov` | **95 passed**, 92 % total |
| Cobertura `locoloco_solver` | solver 80 %, candidatos 95 %, scoring 94 %, modelos 98 % |
| `scripts/generate_contracts.py --check` | OK |
| Docker build de API, worker y migrate | OK con OR-Tools 9.15.6755 |
| API `/health`, `/ready` y proxy web `/api/health` | 200 |
| Solve real dentro del worker | `complete`, 1 alternativa válida |
| Referencia `room_living` | 3 alternativas válidas y deterministas |
| Swap referencia `room_bed_1`/`room_bed_2` | 2 alternativas válidas, intercambio completo y bloqueados intactos |
| Diversidad inalcanzable | `partial` + `NO_DIVERSE_SOLUTIONS` |
| Sin candidatos / poda extrema | `infeasible` + diagnóstico accionable, nunca salida silenciosa |

## 5. Límites y deuda no bloqueante

- Los muebles bloqueados no reciben variables CP-SAT; permanecen fijos en el snapshot propuesto y el validador comprueba su inmovilidad.
- Las clearances del catálogo actual son blandas, por lo que el grafo usa solapes y zonas duras. Si el catálogo incorpora clearances obligatorias, deberán añadirse como conflictos.
- Las anclas por `groupKey` no se implementaron: el catálogo no define relaciones funcionales ni existe fixture con grupos.
- El grafo se materializa como lista de pares; la representación con bitsets y el benchmark p95 con 50 muebles móviles quedan para P7.
- El timeout por reloj no promete reproducibilidad estricta; el determinismo se verifica en ejecuciones que terminan sin agotar el presupuesto, como exige la arquitectura.
- El solver asume un plano base válido. La importación, edición y rechazo de geometría inválida pertenecen a P1/P2/P5.

## 6. Estado

P3 queda **completado para el alcance de librería**. Los criterios de salida de PLAN se cumplen: fixtures con soluciones conocidas, bloqueados inamovibles, determinismo sin timeout, puntuaciones y diversidad. API, persistencia, jobs, cancelación y aceptación/versionado se implementaron posteriormente en P4; la UI pertenece a P5.
