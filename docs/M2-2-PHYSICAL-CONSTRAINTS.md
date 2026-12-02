# M2.2 — Restricciones físicas y espacios de uso

| Campo            | Valor                                                            |
| ---------------- | ---------------------------------------------------------------- |
| Fecha            | 2026-11-26                                                       |
| Base             | M1 (`af1f207`) + auditoría M2.1                                  |
| Objetivo         | Impedir que el optimizador publique distribuciones inutilizables |
| Alcance          | Espacios de uso, puertas, ventanas, pasos y circulación          |
| Fuera de alcance | Agrupación semántica, orientación funcional, rendimiento y UI    |
| Cambios de UI    | Ninguno                                                          |
| Evidencia        | `docs/evidence/m2-2/validation-results.json`                     |
| Reproducción     | `.venv\Scripts\python.exe scripts/m2_2_validate.py`              |
| Git              | Sin commit ni push                                               |

## 1. Resumen

M2.2 convierte en **duras** las comprobaciones que M2.1 detectó como
insuficientes:

- los espacios de uso imprescindibles ya no son solo una penalización de
  score;
- puertas, pasos y ventanas se protegen con geometría basada en la abertura
  real, en ambos lados cuando corresponde y considerando el barrido de la hoja;
- la generación de candidatos, el grafo de conflictos de CP-SAT y el validador
  final aplican la misma política;
- una alternativa que no pasa la revalidación se descarta y se busca otra
  asignación;
- un alcance sin muebles móviles devuelve `infeasible` sin inventar una
  alternativa vacía.

Resultado de la validación:

- **30 alternativas generadas, 30 válidas** para el validador final.
- **0 alternativas con incidencias funcionales** en el checker independiente.
- **1/1 swap clásico** y **3/3 swaps modernos completos**.
- El intercambio moderno entre los dos dormitorios secundarios, que inicialmente
  chocaba con `AISLE_TOO_NARROW`, encuentra una asignación válida tras **17
  reintentos**; no se relajó ninguna restricción.
- El hall moderno, sin muebles móviles, devuelve `infeasible` con
  `NO_ITEMS_IN_SCOPE` y **0 alternativas**.
- Los 17 E2E aislados siguen pasando.

## 2. Restricciones implementadas

### 2.1 Espacios de uso

**Direcciones esenciales.** Se consideran esenciales todas las direcciones con
clearance positivo del catálogo o de la instancia (`front`, `back`, `left`,
`right`). Las zonas se construyen con `clearance_zones`, por lo que siguen la
rotación y las dimensiones reales de cada mueble, y se recortan a la habitación
para las comprobaciones de alcance.

**Bloqueo.** Un mueble no puede invadir la zona de uso de otro mueble ni un
obstáculo fijo. La regla se aplica en:

1. `generate_candidates`: rechazo duro `USE_SPACE_BLOCKED` contra obstáculos
   fijos, mobiliario bloqueado y zonas de uso ya fijadas.
2. `build_conflict_graph`: conflicto candidato-candidato si una huella ocupa la
   zona de uso de otro o si dos zonas incompatibles se solapan.
3. `validate_plan_geometry`: violaciones duras `USE_SPACE_BLOCKED` y
   `USE_SPACE_OVERLAP`.

**Mobiliario bloqueado y obstáculos.** Los muebles bloqueados entran como
obstáculos y como propietarios de zonas de uso. Los obstáculos externos
(`FixedObstacle`) solo tienen huella: cualquier invasión de una zona de uso es
dura. Como excepción documentada, dos muebles **ya bloqueados** en el plano base
pueden conservar un solape preexistente: no lo introduce el solver y bloquearlo
haría imposible resolver los planos de ejemplo; cualquier mueble móvil sí se
valida contra ellos.

**Compatibilidad de uso compartido.** El motor permite compartir una zona
únicamente para parejas de categorías que funcionalmente pueden usarla juntas.
No se impone proximidad ni agrupación; solo se decide si un solape ya existente
es admisible. La matriz mínima es:

- mesa ↔ silla / sillón / sofá / mueble de TV / mesa;
- cama ↔ mesilla / cómoda;
- sofá ↔ sillón / mueble de TV / mesa;
- sillón ↔ mueble de TV;
- escritorio ↔ silla;
- encimera ↔ electrodoméstico / silla / encimera;
- electrodoméstico ↔ electrodoméstico;
- sanitario ↔ sanitario.

Las parejas no listadas no pueden compartir. En particular, dos camas, dos
sillas o dos armarios no pueden usar la misma zona de uso.

### 2.2 Puertas, ventanas y pasos

La protección ya no es un cuadrado fijo de 800 mm:

- **Puerta con hoja (`swing` informado):** se protege el **ancho completo** de la
  abertura y se añade el sector barrido por la hoja, con radio igual al ancho de
  la puerta y el ángulo/`hinge`/`side` declarados.
- **Puerta sin `swing` (corredera o abertura abierta):** se exige una banda
  mínima de paso de `min(ancho, door_clearance_mm)`; no se exige que todo el
  ancho de una abertura de 2 m quede vacío.
- **Paso (`passage`):** se trata como acceso real con
  `min(ancho, passage_clearance_mm)` de banda mínima. Ya no se ignora.
- **Ambos lados:** para cada abertura se calcula la zona interior de cada
  habitación adyacente, no solo la de `opening.roomId`.
- **Ventanas:** zona de ancho real y profundidad `window_access_mm`; un mueble
  por encima del antepecho que ocupa la zona produce `WINDOW_BLOCKED` duro. Las
  ventanas sin `sillMm` se mantienen como dato incompleto y no generan zona
  protegida (limitación explícita).
- **Vanos contiguos:** `opening_living_kitchen` y `opening_kitchen_living` se
  procesan con sus offsets reales; no se fusionan ni se desplazan. El plano
  moderno sigue siendo válido con ambos vanos.

### 2.3 Circulación

`evaluate_circulation` recibe ahora **todas las zonas de acceso** (puertas y
pasos) y mantiene las comprobaciones duras:

- cada acceso debe alcanzar una componente libre común;
- debe existir una ruta con el ancho mínimo configurado (`min_aisle_mm`, 600 mm
  por defecto);
- `free_connected`, `connected` y `min_aisle_ok` siguen siendo condiciones
  duras;
- la superficie libre (`free_area`) no se usa como sustituto de la superficie
  accesible: la validación de ruta usa la rejilla erosionada (`passable`) y el
  score mantiene su propia métrica de circulación.

El objetivo funcional de referencia es la zona central accesible de la
habitación; las zonas de uso se protegen por separado. No se ha añadido todavía
un grafo de rutas entre habitaciones (fuera de alcance).

### 2.4 Validación final e integridad

Cada alternativa se revalida antes de publicarse con `validate_plan_geometry`.
El validador ahora comprueba además:

- identidad del conjunto de muebles: `FURNITURE_MISSING` / `FURNITURE_ADDED`;
- bloqueados: `LOCKED_MISSING` / `LOCKED_MOVED`;
- espacios de uso: `USE_SPACE_BLOCKED` / `USE_SPACE_OVERLAP`;
- accesos: `DOOR_BLOCKED`, `PASSAGE_BLOCKED`, `DOOR_SWING_BLOCKED`;
- ventanas: `WINDOW_BLOCKED`.

Si una asignación de CP-SAT no pasa la revalidación, se prohíbe y se busca otra.
`max_validation_retries` se ha elevado de 2 a 20 porque el caso de swap entre
los dormitorios secundarios modernos necesitaba 17 reintentos para encontrar una
asignación válida. No se ha relajado ninguna restricción: solo se agota la
búsqueda de una solución compatible.

### 2.5 Alcance vacío

`NO_ITEMS_IN_SCOPE` pasa a ser un diagnóstico **duro** y
`CandidateSet.ready_for_solver` es `False`. El solver devuelve `infeasible` con
0 alternativas. Ya no se publica una propuesta sin movimientos con un score
artificial.

## 3. Archivos modificados

Producción:

- `libs/python/locoloco_geometry/src/locoloco_geometry/models.py`
  (`passage_clearance_mm`).
- `libs/python/locoloco_geometry/src/locoloco_geometry/shapes.py`
  (ancho real, `passage`, `door_swing_zone`, política de uso compartido).
- `libs/python/locoloco_geometry/src/locoloco_geometry/validator.py`
  (espacios de uso duros, aberturas, integridad, circulación).
- `libs/python/locoloco_solver/src/locoloco_solver/candidates.py`
  (rechazo duro en candidatos, grafo de conflictos con espacios de uso).
- `libs/python/locoloco_solver/src/locoloco_solver/models.py`
  (reintentos de validación).
- `apps/worker/src/locoloco_worker/main.py` (20 reintentos).

Pruebas y evidencia:

- `tests/unit/test_physical_constraints.py`
- `tests/unit/test_geometry.py`, `test_solver_candidates.py`,
  `test_solver_optimization.py` (expectativas actualizadas a restricciones
  duras)
- `scripts/m2_2_validate.py`
- `docs/evidence/m2-2/validation-results.json` y `README.md`
- Este documento.

No se ha modificado Angular, la UI, el contrato REST ni la estructura de datos.

## 4. Resultados

### 4.1 Estado de partida

| Vivienda | Plan válido | Violaciones duras | Calidad inicial   |
| -------- | ----------- | ----------------- | ----------------- |
| Clásica  | Sí          | 0                 | 0                 |
| Moderna  | Sí          | 0                 | 3 `WALL_AFFINITY` |

La vivienda clásica deja de tener los 9 avisos de clearance de M2.1: los casos
que eran compartidos funcionalmente están ahora en la matriz de compatibilidad,
y los que no lo eran se consideran duros.

### 4.2 Redistribuciones

| Vivienda | Habitaciones | Completas |          Infeasibles | Alternativas |
| -------- | -----------: | --------: | -------------------: | -----------: |
| Clásica  |            7 |         7 |                    0 |           14 |
| Moderna  |            7 |         6 | 1 (hall sin muebles) |           12 |

Todas las alternativas publicadas pasaron `validate_plan_geometry` y el checker
independiente. No hay `USE_SPACE_*`, `DOOR_*`, `PASSAGE_*` ni `WINDOW_*` en las
alternativas finales.

### 4.3 Swaps

| Vivienda | Par                         | Estado   | Alternativas válidas |
| -------- | --------------------------- | -------- | -------------------: |
| Clásica  | `room_bed_1` ↔ `room_bed_2` | complete |                  1/1 |
| Moderna  | `room_bed_1` ↔ `room_bed_3` | complete |                  1/1 |
| Moderna  | `room_bed_1` ↔ `room_bed_2` | complete |                  1/1 |
| Moderna  | `room_bed_2` ↔ `room_bed_3` | complete |                  1/1 |

El último par necesitó 17 reintentos; la primera asignación óptima de CP-SAT
fallaba por `AISLE_TOO_NARROW` y las siguientes también hasta encontrar una
compatible. El E2E que selecciona esos dos dormitorios vuelve a pasar.

### 4.4 Casos M2.1 reproducidos

| Caso                                             | Antes M2.1                            | M2.2                                    |
| ------------------------------------------------ | ------------------------------------- | --------------------------------------- |
| `clearance_overlap` (dos sillas frente a frente) | válido, solape de uso no detectado    | `USE_SPACE_OVERLAP` duro                |
| `door_shared_one_side`                           | válido, puerta bloqueada en el lado B | `DOOR_BLOCKED` + `AISLE_TOO_NARROW`     |
| `door_width_1600`                                | válido, 400 mm invadidos              | `DOOR_BLOCKED` + `DOOR_SWING_BLOCKED`   |
| `passage_only`                                   | inválido, `NO_DOOR_ACCESS`            | válido: el paso cuenta como acceso      |
| `passage_blocked_with_door`                      | válido, paso bloqueado                | `PASSAGE_BLOCKED` duro                  |
| `window_tall`                                    | válido, ventana bloqueada             | `WINDOW_BLOCKED` duro                   |
| `empty_scope`                                    | alternativa vacía                     | `infeasible`, 0 alternativas            |
| `orientation_back_to_wall`                       | válido                                | válido: orientación queda fuera de M2.2 |

Los casos negativos de M2.1 se convierten en rechazos o en soluciones
corregidas. `passage_only` es el único cambio de clasificación: un paso abierto
es ahora una vía de acceso legítima.

### 4.5 Validación independiente

`scripts/m2_2_validate.py` comprueba cada alternativa con Shapely y con la
política de aberturas, además del validador final. Resultado:

- **30/30 alternativas** con `engine_valid = true`;
- **30/30** con `functional = []`;
- **0** pérdidas, duplicados o movimientos de bloqueados;
- **todos** los movimientos de swap son `swap`, no `stay` parcial.

## 5. Falsos negativos comprobados

- La redistribución de todas las habitaciones de ambas viviendas sigue
  generando soluciones; no se ha perdido la viabilidad de las habitaciones
  conocidas.
- Los swaps clásico y los tres pares de dormitorios modernos siguen siendo
  viables.
- El swap entre los dos dormitorios secundarios modernos requería más
  reintentos: se corrigió la capacidad de reintento, no la restricción.
- El hall moderno no tiene muebles móviles; devuelve un estado correcto en vez
  de una alternativa falsa.
- Los planos de ejemplo conservan 0 violaciones duras.

## 6. Pruebas y validaciones ejecutadas

| Comprobación              | Resultado                                             |
| ------------------------- | ----------------------------------------------------- |
| Python unitarias/contrato | **122 passed**                                        |
| Python integración        | **30 passed**                                         |
| Angular                   | **139 passed**                                        |
| Playwright E2E aislado    | **17 passed** (1,3 min)                               |
| Ruff check / format       | OK (129 archivos, incluye `scripts/m2_2_validate.py`) |
| mypy                      | OK (47 archivos de producción)                        |
| ESLint / typecheck        | OK                                                    |
| Evidencia M2.2            | `docs/evidence/m2-2/validation-results.json`          |
| Base de desarrollo        | Sin escrituras; solo se usó la BD E2E aislada         |

Comandos:

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m pytest -m integration -q
.venv\Scripts\python.exe scripts/m2_2_validate.py
npm run web:test
npm run lint:js
npm run typecheck:js
npm run web:build
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/e2e.ps1 up
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/e2e.ps1 reset-db
$env:E2E_BASE_URL='http://127.0.0.1:8090'; npx playwright test
```

## 7. Limitaciones y pendientes

- **Sin agrupación semántica**: no se exige que la mesilla esté junto a la cama
  ni que las sillas rodeen la mesa. La matriz de compatibilidad solo decide qué
  zonas pueden compartirse.
- **Sin orientación funcional**: una cama con el frente contra la pared sigue
  siendo válida. M2.1 lo documentó como hallazgo independiente.
- **Sin habitaciones irregulares**: el contrato sigue limitado a rectángulos de
  cuatro vértices.
- **Barrido de puerta aproximado**: el sector se calcula con radio y ángulo;
  no modela el grosor de la hoja ni topes.
- **Ventanas sin antepecho**: se ignoran en la protección automática; requieren
  una decisión de contrato.
- **Circulación intra-habitación**: se valida acceso ↔ zona central; no hay un
  grafo completo de rutas entre habitaciones.
- **Uso frente a acceso**: se protege la huella frente a puertas/pasos y el
  barrido de la hoja, pero no se prohíbe que una zona de uso se solape con una
  zona de acceso. Es una frontera deliberada para no invalidar los planos de
  ejemplo; requiere una fase posterior de criterios por tipología.
- **Bloqueados preexistentes**: los solapes entre dos muebles ya bloqueados no
  se reintroducen como error nuevo; los muebles móviles sí se validan contra
  ellos.
- **Grafo conservador**: CP-SAT usa las zonas de uso sin recortar a la
  habitación para no aceptar combinaciones que el validador final rechazaría;
  el validador final sí recorta. Es una diferencia conservadora, no una
  relajación.
- **Rendimiento**: no se ha optimizado; el aumento de reintentos es una
  corrección de completitud, no una mejora de rendimiento.
- **UI**: sin cambios. El diálogo existente muestra los códigos de diagnóstico
  nuevos a través del contrato actual.

## 8. Conclusión

M2.2 cierra el hueco central de M2.1: una distribución ya no puede publicarse
como `complete` si ocupa un espacio de uso imprescindible, bloquea una puerta o
un paso, tapa una ventana, o pierde/desplaza mobiliario bloqueado. Las dos
viviendas siguen siendo resolubles y los casos negativos reproducibles se
rechazan sin relajar restricciones. La siguiente fase debe abordar la semántica
funcional (agrupación y orientación) y la optimización, que quedan expresamente
fuera de este cambio.
