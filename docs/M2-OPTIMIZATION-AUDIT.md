# M2.1 — Auditoría del motor de redistribución

| Campo           | Valor                                                                |
| --------------- | -------------------------------------------------------------------- |
| Fecha           | 2026-11-26                                                           |
| Base auditada   | `af1f207` (cierre de M1)                                             |
| Alcance         | Generación de candidatos, CP-SAT, validación independiente y scoring |
| Viviendas       | `Viviendas de ejemplo` (clásica) y `Vivienda moderna`                |
| Evidencia       | `docs/evidence/m2-optimization/audit-results.json`                   |
| Reproducción    | `.venv\Scripts\python.exe scripts/m2_audit.py --scope all`           |
| Cambios de prod | Ninguno; solo script de auditoría, casos y documentación             |
| Git             | Sin commit ni push                                                   |

## 1. Resumen ejecutivo

El motor es **seguro en las colisiones duras** que ya modela: en las 39
alternativas reales generadas no apareció ninguna huella solapada, ningún mueble
fuera de su habitación, ningún bloqueado movido y ningún intercambio incompleto.
La validación independiente confirma esos puntos y la ejecución es determinista.

Sin embargo, **todavía no es fiable para redistribuir de forma funcional**. Las
tres conclusiones principales son:

1. **El espacio de uso no es una restricción dura ni forma parte de CP-SAT.**
   `clearance` y ventanas son códigos `quality`; el grafo de conflictos solo
   compara huellas. En la vivienda clásica, 12 de 20 alternativas tienen al menos
   un solape de zona de uso en la habitación seleccionada; en la moderna, 14 de 19. Hay alternativas marcadas `complete` con 6–8 solapes de espacio de uso.
2. **La accesibilidad de puertas y pasos está incompleta.** La zona de puerta se
   limita a 800×800 mm, se aplica solo al lado de `opening.roomId` y no usa el
   ancho real ni el `swing`; los `passage` se ignoran. En la vivienda moderna hay
   alternativas completas con 1–2 muebles dentro del ancho completo de una
   abertura de 2000 mm.
3. **El resultado matemáticamente válido no es necesariamente funcional.** El
   objetivo de CP-SAT maximiza una puntuación local por candidato, mientras que
   la puntuación final se calcula con la validación global. No hay restricciones
   de orientación, agrupación ni adyacencia: aparecen camas con el frente contra
   la pared, mesillas a 3 m de la cama y una silla de comedor a 3,47 m de la
   mesa.

Clasificación: **3 hallazgos críticos, 8 altos, 8 medios y 4 bajos**.
El plan de corrección priorizado está en la sección 8.

## 2. Método y reproducibilidad

### 2.1 Entradas

- Catálogo canónico: `data/catalog/furniture-catalog.json`.
- Vivienda clásica: `data/examples/apartment_8_rooms_reference.json`
  (7 habitaciones, 28 muebles).
- Vivienda moderna: `data/examples/casa_moderna_3_dormitorios.json`
  (7 habitaciones, 34 muebles).
- 12 casos sintéticos en `docs/evidence/m2-optimization/cases/`.

### 2.2 Ejecución

Se usa la API pública del solver en proceso (`generate_candidates` y
`solve_redistribution`), sin API HTTP, sin worker y **sin escribir en
PostgreSQL**. Las opciones reproducen las de la UI: 3 alternativas, diversidad
mínima 300 mm, semilla 42, 90 s, rotaciones 0/90/180/270, `preserveRoomFunction`
activo salvo en el caso que lo desactiva expresamente.

### 2.3 Validación independiente

El checker de `scripts/m2_audit.py` no reutiliza el resultado de
`validate_plan_geometry` como única fuente. Con Shapely comprueba:

- contención en la habitación y compatibilidad de tipo;
- solapes de huellas;
- bloqueados que cambian de habitación, pose o altura;
- zonas de uso ocupadas por otros muebles;
- solape entre zonas de uso de dos muebles distintos;
- puertas y pasos en **ambos lados** y con el **ancho completo** de la abertura;
- ventanas bloqueadas por muebles por encima del antepecho;
- orientación de muebles con afinidad `back` (frente fuera de la habitación);
- distancias de compañía (silla-mesa, mesilla-cama, mesa de centro-sofá).

Limitación del checker: las zonas de puerta usan el ancho completo y 800 mm de
profundidad; no modelan la hoja con precisión milimétrica. Los casos sintéticos
están diseñados para que la diferencia sea inequívoca.

### 2.4 Evidencia

`docs/evidence/m2-optimization/audit-results.json` contiene resultados
completos por habitación, alternativa, caso y sonda de rendimiento. Los casos
JSON se pueden inspeccionar individualmente y el README de la carpeta explica
las claves.

## 3. Pipeline actual

```text
PlanDocument + Catalog
        |
        v
generate_candidates
  - anclas: original, pared, esquina, centro, rejilla
  - rechazo duro: fuera de habitación, obstáculo/bloqueado, puerta (800 mm)
  - calidad: afinidad de pared, clearance, ventana
  - poda por ítem y total
  - grafo de conflictos por huella
        |
        v
CP-SAT
  - Exactamente uno por mueble
  - Destino de swap
  - Conflictos de huella
  - Capacidad de área (solo swap)
  - Diversidad respecto a asignaciones previas
  - Objetivo: suma de objectiveScore local
        |
        v
validate_plan_geometry
  - durezas: contención, solape, puerta asignada, techo, tipo, circulación
  - calidad: pared, clearance, ventana
        |
        v
score_plan
  - circulación, espacio libre, funcionalidad, equilibrio visual
        |
        v
3 alternativas ordenadas por score global
```

La separación entre candidatos y validador es correcta como arquitectura, pero
ambos usan definiciones distintas de "funcional": el candidato solo mira
obstáculos fijos y el validador degrada el espacio de uso a calidad.

### 3.1 Cobertura solicitada

| Aspecto solicitado         | Dónde se ha comprobado                                                  | Resultado                                                                                               |
| -------------------------- | ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Generación de candidatos   | `candidates.py`, `test_solver_candidates.py`, resultados por habitación | Determinista y deduplicada; anclajes solo sobre bounding box; poda agresiva                             |
| Restricciones CP-SAT       | `solver.py:170-256`, swaps y alternativas reales                        | Exactamente uno, conflictos de huella, destino swap y capacidad; faltan uso, puertas, ventanas y grupos |
| Detección de colisiones    | Grafo de conflictos + checker independiente                             | 0 solapes de huella en 39 alternativas reales; no detecta solapes de zonas de uso                       |
| Habitaciones rectangulares | `plan.py:48-71`, `validator.py:168-230`                                 | Único formato soportado; L/U rechazadas                                                                 |
| Habitaciones irregulares   | UI `plan.models.ts`/`plan-geometry.ts` frente al backend                | Contrato inconsistente; el backend no puede importarlas                                                 |
| Accesibilidad de puertas   | `shapes.py:183-195`, `validator.py:69-122`, casos sintéticos            | Un solo lado, 800 mm fijos, sin swing; `passage` ignorado                                               |
| Accesibilidad de ventanas  | `validator.py:394-425`, caso `window_tall`                              | Solo calidad; se acepta bloqueo                                                                         |
| Espacio de uso por tipo    | Catálogo de clearances, `validator.py:354-392`, casos                   | Solo calidad; no entra en CP-SAT                                                                        |
| Circulación entre zonas    | `circulation.py`, métricas por habitación                               | Buena dentro de cada habitación; no valida el paso entre habitaciones ni pasos                          |
| Mobiliario bloqueado       | `_check_locked`, swaps reales                                           | Correcto: 0 bloqueados movidos en 39 alternativas                                                       |
| Intercambio completo       | `_swap_destinations`, `solver.py:192-204`, swaps reales                 | Correcto: 6/6 alternativas completas                                                                    |
| Calidad y diversidad       | `solver.py:356-373`, `score_plan`, alternativas                         | Diversidad solo por centros; alternativas con defectos funcionales                                      |
| Coherencia del scoring     | `local_candidate_scores` frente a `score_plan`                          | Dos funciones distintas; el óptimo local no es el mejor global                                          |
| Rendimiento e inviabilidad | Sondas de 50 muebles, `room_bath_2`, `two_large_items_plan`             | Inviabilidad segura; candidatos no acotados y poda puede falsear inviabilidad                           |
| Validación independiente   | `scripts/m2_audit.py`, casos sintéticos                                 | Confirma durezas actuales; descubre defectos funcionales no modelados                                   |

## 4. Resultados en las dos viviendas

### 4.1 Estado de partida

| Vivienda | Plan válido | Violaciones duras | Calidad inicial                           |
| -------- | ----------- | ----------------- | ----------------------------------------- |
| Clásica  | Sí          | 0                 | 9 `CLEARANCE_BLOCKED`                     |
| Moderna  | Sí          | 0                 | 10 `CLEARANCE_BLOCKED`, 3 `WALL_AFFINITY` |

Los propios planos de ejemplo ya contienen problemas de espacio de uso. Esto es
relevante para la auditoría: no todos los defectos observados después de
redistribuir son introducidos por el solver; algunos vienen del estado inicial.

### 4.2 Vivienda clásica

| Habitación     | Estado   | Alt. | Candidatos | Conflictos | Puntuaciones          | Códigos suaves      | Clearance/uso* | Puerta* | Orientación* |
| -------------- | -------- | ---: | ---------: | ---------: | --------------------- | ------------------- | -------------: | ------: | -----------: |
| `room_living`  | complete |    3 |        560 |     13.061 | 81,0 / 81,0 / 79,4    | `CLEARANCE_BLOCKED` |            3/3 |       0 |            3 |
| `room_kitchen` | complete |    3 |        320 |      5.721 | 100,0 / 86,0 / 86,0   | `CLEARANCE_BLOCKED` |            2/2 |       0 |            2 |
| `room_bed_1`   | complete |    3 |        160 |        618 | 79,0 / 79,0 / 79,0    | `CLEARANCE_BLOCKED` |            3/3 |       0 |            0 |
| `room_bed_2`   | complete |    3 |        320 |      8.922 | 78,1 / 78,0 / 77,5    | `CLEARANCE_BLOCKED` |            3/3 |       0 |            3 |
| `room_bath_1`  | complete |    3 |         80 |          0 | 100,0 / 100,0 / 100,0 | —                   |            0/0 |       0 |            1 |
| `room_bath_2`  | partial  |    2 |         59 |          0 | 96,0 / 75,0           | `CLEARANCE_BLOCKED` |            1/1 |       0 |            2 |
| `room_hall`    | complete |    3 |         80 |          0 | 100,0 / 100,0 / 100,0 | —                   |            0/0 |       0 |            1 |

\* Número de alternativas (de las 3, o 2 en `room_bath_2`) con al menos un
hallazgo de ese tipo en la habitación seleccionada.

### 4.3 Vivienda moderna

| Habitación     | Estado   | Alt. | Candidatos | Conflictos | Puntuaciones          | Códigos suaves      | Clearance/uso* | Puerta* | Orientación* |
| -------------- | -------- | ---: | ---------: | ---------: | --------------------- | ------------------- | -------------: | ------: | -----------: |
| `room_living`  | complete |    3 |        640 |     18.707 | 77,6 / 77,6 / 77,6    | `CLEARANCE_BLOCKED` |            3/3 |       1 |            3 |
| `room_kitchen` | complete |    3 |        640 |     22.185 | 78,9 / 78,1 / 78,1    | `CLEARANCE_BLOCKED` |            3/3 |       3 |            0 |
| `room_bed_1`   | complete |    3 |        240 |      1.174 | 100,0 / 100,0 / 100,0 | —                   |            0/0 |       0 |            3 |
| `room_bed_3`   | complete |    3 |        320 |      9.890 | 95,7 / 79,8 / 79,2    | `CLEARANCE_BLOCKED` |            2/3 |       0 |            3 |
| `room_bath_1`  | complete |    3 |        400 |      7.803 | 88,8 / 88,8 / 82,6    | `CLEARANCE_BLOCKED` |            3/2 |       0 |            3 |
| `room_bed_2`   | complete |    3 |        320 |      9.939 | 74,7 / 73,7 / 72,6    | `CLEARANCE_BLOCKED` |            3/3 |       0 |            0 |
| `room_hall`    | partial  |    1 |          0 |          0 | 93,0                  | —                   |            0/0 |       0 |            0 |

### 4.4 Agregado de las 39 alternativas reales

| Métrica                                                         |                                  Clásica |              Moderna |
| --------------------------------------------------------------- | ---------------------------------------: | -------------------: |
| Alternativas generadas                                          |                                       20 |                   19 |
| Con al menos un clearance ocupado en la habitación seleccionada |                                12 (60 %) |            14 (74 %) |
| Con al menos un solape de zonas de uso                          |                                12 (60 %) |            14 (74 %) |
| Con al menos un problema de orientación                         |                                12 (60 %) |            12 (63 %) |
| Con al menos un bloqueo de puerta a ancho completo              |                                        0 |             4 (21 %) |
| Con ventana bloqueada en la habitación seleccionada             |                                        0 |                    0 |
| Alternativas sin ningún movimiento                              | 3 (una por habitación de un solo mueble) | 1 (hall sin muebles) |
| Solapes de huellas                                              |                                        0 |                    0 |
| Muebles fuera de habitación                                     |                                        0 |                    0 |
| Bloqueados movidos                                              |                                        0 |                    0 |

La ausencia de solapes de huella y de bloqueados movidos es un punto fuerte. El
problema es que “no solaparse” no equivale a “poder usar el mueble”.

### 4.5 Casos concretos relevantes

- **Cocina moderna**: la alternativa con mejor score (78,9) tiene **2 muebles
  dentro del ancho completo** de la abertura `opening_living_kitchen` (2000 mm);
  la siguiente (78,1) tiene 1. El score no penaliza ese bloqueo.
- **Dormitorio principal moderno**: las tres alternativas puntúan 100,0 y
  presentan **2 problemas de orientación**; una mesilla queda a **3005 mm** de
  la cama. El score no lo detecta.
- **Salón clásico**: una silla de comedor queda a **3467 mm** de la mesa
  bloqueada en dos alternativas; otra a 455 mm. No existe restricción de
  agrupación mesa-sillas.
- **Hall moderno**: no hay muebles móviles; el solver devuelve una alternativa
  sin movimientos con score 93,0 y estado `partial`. Si se pide una sola
  alternativa, el estado puede ser `complete`.
- **Baño secundario clásico**: una propuesta intermedia se descarta por
  `AISLE_TOO_NARROW`; las dos alternativas publicadas son válidas. El reintento
  del validador funciona, pero alarga la resolución hasta 12,5 s.

### 4.6 Intercambio, bloqueados y determinismo

- Intercambio clásico `room_bed_1` ↔ `room_bed_2`: 3 alternativas, todas con
  `swap_complete = true` y `locked_changes = []`.
- Intercambio moderno `room_bed_1` ↔ `room_bed_3`: 3 alternativas, todas
  completas y sin cambios en bloqueados.
- Diversidad media entre alternativas: 483–975 mm (clásica) y 500–1081 mm
  (moderna), por encima de 300 mm.
- Dos ejecuciones idénticas de `room_bath_1` producen el mismo resultado salvo
  `elapsedMs`: **determinismo confirmado**.

## 5. Hallazgos críticos

### C-01 — El espacio de uso no es una restricción dura ni entra en CP-SAT

**Evidencia.**

- `validate_plan_geometry` clasifica `CLEARANCE_BLOCKED` como `quality`
  (`libs/python/locoloco_geometry/src/locoloco_geometry/validator.py:354-392`).
- El grafo de conflictos solo compara huellas
  (`libs/python/locoloco_solver/src/locoloco_solver/candidates.py:643-684`).
- La calidad local solo mira `obstacles` fijos/bloqueados, no otros muebles
  móviles (`candidates.py:468-480`).
- El objetivo de CP-SAT es la suma de `objectiveScore` local
  (`solver.py:249-255`), no la puntuación global.
- Resultado real: 12/20 alternativas clásicas y 14/19 modernas con clearance
  ocupado; el caso sintético `clearance_overlap` es válido, sin ningún código
  de calidad, y tiene **112.500 mm²** de solape entre las zonas de uso de dos
  sillas.
- Resultado real: alternativas `complete` con 6–8 solapes de clearance en
  `room_bed_2` clásico y `room_kitchen` moderno.

**Impacto.** El usuario puede recibir una distribución “válida” en la que no se
puede abrir un armario, sacar una silla o usar la cama. Es exactamente el caso
de “matemáticamente válida pero no funcional” que M2.1 debía detectar. Es el
hallazgo de mayor gravedad porque afecta al objetivo central del producto.

**Causa.** El motor trata el espacio de uso como una preferencia estética
(penalty de score), no como una condición de viabilidad. Además, dos zonas de
uso pueden solaparse entre sí sin que ninguna huella esté dentro de la otra; el
validador tampoco detecta ese caso.

**Corrección propuesta.**

1. Añadir al grafo de conflictos los pares candidato-candidato cuyas huellas o
   zonas de uso requeridas se solapen.
2. Convertir `CLEARANCE_BLOCKED` en dura para las direcciones declaradas
   (`front`/`side`/`back`) o, como mínimo, en una restricción configurable con
   `strict` por defecto.
3. Incluir el solape zona-de-uso ↔ zona-de-uso como violación funcional.
4. No publicar como `complete` una alternativa con violaciones funcionales
   duras; devolver `infeasible` o `partial` con diagnóstico accionable.
5. Añadir tests con los dos casos sintéticos de clearance y con las habitaciones
   reales que hoy fallan.

**Prioridad:** P0.

### C-02 — Puertas y pasos: un solo lado, 800 mm fijos, sin swing y sin `passage`

**Evidencia.**

- `door_access_zone` usa `config.door_clearance_mm` como ancho y profundidad,
  no el ancho de la abertura (`libs/python/locoloco_geometry/src/locoloco_geometry/shapes.py:183-195`).
- `_prepare_room` solo procesa `opening.kind == "door"` y solo el `room_id` del
  hueco (`candidates.py:205-220`); `_door_zones` hace lo mismo
  (`validator.py:69-122`).
- `passage` no se procesa en candidatos ni en el validador; la circulación solo
  recibe zonas de puerta.
- Caso `door_shared_one_side`: plano válido, solver `complete`, y un armario
  bloquea **495.000 mm²** de la puerta en el lado B, que no está asignado al
  hueco. El validador no lo ve.
- Caso `door_width_1600`: plano válido, solver `complete`, y una silla ocupa
  **146.250 mm²** dentro del ancho real de una puerta de 1600 mm; la zona de
  800 mm no la cubre.
- Caso `passage_only`: una habitación con solo un `passage` recibe
  `NO_DOOR_ACCESS`; el solver devuelve `infeasible`/`INVALID_SOLUTION`.
- Caso `passage_blocked_with_door`: plano válido con otra puerta; un sofá ocupa
  **1.200.000 mm²** del paso y el validador lo acepta.
- En la vivienda moderna, `opening_living_kitchen` mide 2000 mm; hay 4
  alternativas reales con bloqueo a ancho completo en la habitación
  seleccionada, incluidas 2 en la cocina.

**Impacto.** Se puede bloquear una puerta o un paso de circulación sin que el
motor lo detecte, con especial gravedad en aberturas anchas y en el lado no
asignado del hueco.

**Causa.** La zona se modela como un cuadrado de 800 mm centrado en la puerta.
No se usa el ancho del hueco, no se proyecta a ambos lados y no se considera el
`swing`. El tipo `passage` está en el contrato pero no en el motor.

**Corrección propuesta.**

1. Calcular la zona con el ancho real de la abertura (`opening.width_mm`) y una
   profundidad igual a `door_clearance_mm`.
2. Proyectar la zona a ambos lados de la pared para cada habitación adyacente,
   no solo a `opening.room_id`.
3. Añadir la huella barrida por la hoja de la puerta cuando exista `swing`.
4. Tratar `passage` como abertura de circulación con el ancho real y el pasillo
   mínimo.
5. Hacer estas comprobaciones duras y añadirlas al grafo de conflictos.
6. Tests: los cuatro casos sintéticos + `opening_living_kitchen` del plano
   moderno.

**Prioridad:** P0.

### C-03 — No se modelan orientación, agrupación ni adyacencia funcional

**Evidencia.**

- `wall_affinity` solo comprueba distancia a la pared
  (`candidates.py:463-467` y `validator.py:299-314`). No distingue `back` de
  `side` ni comprueba que el frente mire al interior.
- `Furniture.group_key` existe en el contrato
  (`libs/python/locoloco_domain/src/locoloco_domain/plan.py:152-161`) pero no se
  usa en candidatos, solver ni scoring.
- Caso `orientation_back_to_wall`: cama válida, sin códigos de calidad, con
  **960.000 mm²** de la zona frontal fuera de la habitación; el frente mira a la
  pared.
- En la vivienda moderna, `room_bed_1` puntúa 100,0 con 2 problemas de
  orientación; en la clásica, el salón deja una silla a **3467 mm** de la mesa.
- En la moderna, una mesilla queda a **3005 mm** de la cama en una alternativa
  con score 100,0.

**Impacto.** El resultado puede ser geométricamente legal y visualmente
puntuado, pero no funcional: camas/armarios que se abren contra una pared,
mesillas lejos de la cama, sillas lejos de la mesa, sofá y mesa de centro
desconectados.

**Causa.** El contrato no tiene relaciones de compañía ni orientación; el
scoring solo mide pared, circulación, área libre y equilibrio, no uso real.

**Corrección propuesta.**

1. Validar orientación: para `wall_affinity=back`, la parte trasera debe estar
   junto a la pared y el frente dentro de la habitación; para `side`, el lado
   correspondiente.
2. Usar `group_key` o una tabla de relaciones (cama-mesilla, mesa-sillas,
   sofá-mesa de centro, cocina-electrodomésticos) para limitar distancias y
   garantizar que el grupo comparte habitación.
3. Añadir esas relaciones al objetivo y, cuando sean indispensables, como
   restricciones duras.
4. Tests sintéticos de orientación y agrupación, más aserciones sobre las dos
   viviendas.

**Prioridad:** P0.

## 6. Hallazgos altos

### H-01 — La ventana bloqueada es solo calidad

`validator.py:394-425` y `candidates.py:482-488` generan
`WINDOW_BLOCKED` como `quality`. El caso `window_tall` es válido y bloquea
**225.000 mm²** de una ventana. En las ejecuciones de esta auditoría el solver
evitó ventanas en las alternativas publicadas, pero no hay garantía: un mueble
bloqueado, una habitación pequeña o un candidato forzado pueden bloquearla y
seguir siendo aceptado. **Corrección:** regla dura o configurable por tipo de
ventana; incluir la zona en el grafo de conflictos. **Prioridad:** P1.

### H-02 — Un alcance sin muebles móviles genera una alternativa vacía “válida”

`generate_candidates` añade `NO_ITEMS_IN_SCOPE` con severidad `quality`
(`candidates.py:822-829`), deja `ready_for_solver=True` y el solver construye un
modelo sin variables. El resultado es una propuesta sin movimientos. En el hall
moderno real se publica una alternativa con score 93,0 (`partial`); con una sola
alternativa el estado puede ser `complete`. **Corrección:** devolver
`infeasible`/`NO_ITEMS_IN_SCOPE` sin alternativa, o un estado explícito de
“nada que redistribuir”; no puntuar un no-op como propuesta. **Prioridad:** P1.

### H-03 — La importación/guardado acepta planos geométricamente inválidos

`apps/api/src/locoloco_api/routers/plans.py:26-41` y `:66-85` solo ejecutan
`validate_plan` (límites y catálogo). No llaman a `validate_plan_geometry`; el
endpoint de validación (`:97-108`) también devuelve solo ese informe. El caso
`invalid_geometry_import` demuestra que `validate_plan` devuelve `valid=True`
mientras la geometría tiene `OUT_OF_ROOM`. El solver puede repararlo en algunos
casos, pero no es una garantía y el dato inválido ya está persistido.
**Corrección:** validar geometría en import/save (o en un paso obligatorio
previo) y devolver `422`; conservar `previous_plan` para bloqueados.
**Prioridad:** P1.

### H-04 — CP-SAT optimiza una función distinta de la puntuación publicada

CP-SAT maximiza `candidate.objective_score`
(`libs/python/locoloco_solver/src/locoloco_solver/solver.py:249-255`), una
puntuación local de ancla y códigos. Después, la alternativa se puntúa con
`score_plan` (circulación, área libre, funcionalidad, equilibrio) y se ordena por
ese total (`solver.py:435-449` y `:689`). No hay una segunda optimización ni una
restricción que garantice que la mejor alternativa global sea la encontrada.
Ejemplo real: en la cocina moderna, la alternativa 78,9 tiene 2 bloqueos de
puerta a ancho completo y la 78,1 tiene 1; en `room_bed_1` moderna, 100,0 con 2
problemas de orientación y mesilla a 3 m. **Corrección:** incorporar los
términos funcionales al objetivo o resolver por fases (primero factibilidad
funcional, después score); como mínimo, no ordenar como mejor una alternativa
con más defectos funcionales. **Prioridad:** P1.

### H-05 — El límite de tiempo no acota la generación de candidatos

El reloj de `solve_redistribution` empieza antes de `generate_candidates`, pero
la generación no comprueba el deadline
(`solver.py:459-462` y `:522-534`). Sonda de máximo alcance permitido (50
muebles, 4000 candidatos, 299.488 conflictos): **43,1 s** solo para candidatos;
una petición con `maxSolveSeconds=1` tarda **43,3 s** y termina en `TIMEOUT` sin
alternativas. Una habitación normal con 1 s tarda 2,08 s. En las viviendas, cada
habitación tarda 7,5–12,7 s con 90 s. **Corrección:** presupuesto de tiempo
también para candidatos, índice espacial, límite de pares examinados y
cancelación/progreso; no construir 300k restricciones sin control.
**Prioridad:** P1.

### H-06 — La poda puede convertir un problema factible en `INFEASIBLE`

La poda por ítem/total (`candidates.py:501-640`) conserva una muestra por celda
y por cuota, sin garantizar que quede al menos una combinación compatible. El
caso `pruning_false_infeasible` lo demuestra: con la búsqueda completa hay una
alternativa `complete`; con `maxCandidatesPerItem=1` y `maxTotal=2` el resultado
es `INFEASIBLE` con `SEARCH_PRUNED`. El diagnóstico `SEARCH_PRUNED` es
`quality`, no un error de configuración. **Corrección:** no podar antes de
tener una solución factible; si se poda, usar ensanchamiento iterativo y
reintentar sin poda antes de declarar inviable; exponer el límite causante.
**Prioridad:** P1.

### H-07 — `preserveRoomFunction=false` no funciona

`candidates._preflight` respeta la opción (`candidates.py:369`), pero
`validate_plan_geometry` siempre aplica `ROOM_TYPE_INCOMPATIBLE` como dura
(`validator.py:239-264`). El caso `preserve_room_function` genera 80 candidatos
con la opción desactivada y luego falla con `INVALID_SOLUTION`. La opción
pública no se puede usar. **Corrección:** pasar la opción al validador y a la
aceptación, o retirarla del contrato; decidir una única semántica.
**Prioridad:** P1.

### H-08 — Las habitaciones irregulares no existen en el contrato del backend

`Room.polygon_mm` exige exactamente 4 puntos y un rectángulo alineado a los ejes
(`libs/python/locoloco_domain/src/locoloco_domain/plan.py:48-71`);
`validate_plan_geometry` añade `ROOM_NOT_RECTANGLE` (`validator.py:168-230`). El
caso `irregular_l_shape` ni siquiera se puede construir (`List should have at
most 4 items`). Mientras tanto, la UI tipa `polygonMm: number[][]` y tiene
lógica para polígonos irregulares (`apps/web/src/app/features/plan-editor/plan.models.ts:28-34`,
`plan-geometry.ts:262-288`), y M1 documentó pruebas de habitaciones en L/U. Un
plano en L no se puede importar/guardar en el backend. Además, los anclajes de
pared usan el bounding box, no los tramos interiores del polígono, así que
aunque se relajara el contrato la calidad en esquinas interiores sería pobre.
**Corrección:** decidir el contrato: soportar polígonos simples de extremo a
extremo (validación, área, centroide, anclajes por segmento) o restringir la UI
y la documentación a rectángulos. **Prioridad:** P1.

## 7. Hallazgos medios y bajos

### M-01 — `keepItemsInRoom` no tiene efecto en `redistribute`

La API lo acepta (`apps/api/src/locoloco_api/schemas.py:83-89`) y lo guarda,
pero `_solver_options` del worker no lo usa
(`apps/worker/src/locoloco_worker/main.py:175-201`) y `generate_candidates`
siempre mantiene cada mueble en su habitación en modo `redistribute`
(`candidates.py:843-847`). La UI siempre envía `true` para redistribuir, así que
hoy no se nota, pero el contrato es engañoso. **Corrección:** implementar el
modo cross-room o eliminar la opción. **Prioridad:** P2.

### M-02 — La diversidad solo mide centros y puede rechazar soluciones válidas por redondeo

`_distance_to_target` redondea cada distancia
(`solver.py:161-167`) y la restricción de CP-SAT usa esos enteros
(`solver.py:229-238`), mientras que `_diversity_distance` usa la distancia real
(`solver.py:356-373`). Una solución que el modelo considera diversa puede ser
rechazada después por unos milímetros. Además, dos alternativas con los mismos
muebles en las mismas habitaciones pero rotados pueden considerarse diversas.
**Corrección:** usar la misma métrica exacta en modelo y postcheck, y añadir
rotación/asignación de habitación a la diversidad. **Prioridad:** P2.

### M-03 — La puntuación local tiene sesgos que no representan uso real

`local_candidate_scores` da más circulación cuanto más lejos está el mueble de
la puerta (`60 + distance/25`, `scoring.py:64-103`) y el espacio libre local es
casi constante (100 menos penalizaciones). Esto puede empujar muebles hacia
zonas alejadas de puertas y no distingue una posición que deja pasillo de otra
que no. **Corrección:** calcular circulación local con la rejilla de pasillo o
con distancia a la ruta, no solo a la puerta; penalizar ocupación real.
**Prioridad:** P2.

### M-04 — La capacidad de habitación solo se aplica a `swap` y solo por área

`_room_capacities` se usa solo en swap (`solver.py:218-227`) y suma áreas de
huellas; no considera clearances, formas ni circulación. En `redistribute` no
hay capacidad global, aunque el grafo de conflictos evita solapes. Puede
aceptar una habitación “llena” sin espacio de uso. **Corrección:** aplicar la
capacidad también en redistribute y calcularla con el validador funcional, no
solo con área. **Prioridad:** P2.

### M-05 — La validación de toda la vivienda puede bloquear una habitación válida

`_alternative` valida el plan completo (`solver.py:409-422`), no solo las
habitaciones seleccionadas. Un problema duro preexistente en una habitación no
seleccionada impide publicar alternativas de otra. El caso de importación
inválida se repara porque el mueble está en la habitación seleccionada, pero no
hay garantía general. **Corrección:** validar el alcance y reportar por
habitación; no bloquear por defectos fuera del alcance, o corregirlos antes.
**Prioridad:** P2.

### M-06 — Estados `partial`/`INVALID_SOLUTION` y reparto de tiempo

`room_bath_2` clásico termina `partial`/`INVALID_SOLUTION` tras descartar una
propuesta por `AISLE_TOO_NARROW`; las alternativas publicadas son válidas, pero
el estado es confuso. Además, `slice_seconds = remaining / (alternatives - index)`
puede dejar sin tiempo a las últimas alternativas y `FEASIBLE` se marca como
`timed_out` (`solver.py:524-588`). **Corrección:** distinguir “descartada por
validación” de “timeout”, conservar alternativas válidas y no marcar timeout
solo porque el solver no probó optimalidad. **Prioridad:** P2.

### M-07 — Los planos de ejemplo ya tienen defectos funcionales

La vivienda clásica parte con 9 `CLEARANCE_BLOCKED`; la moderna con 10
`CLEARANCE_BLOCKED` y 3 `WALL_AFFINITY`. Algunos bloqueos de orientación
observados vienen de muebles bloqueados del propio fixture (por ejemplo, la cama
moderna con el frente hacia la pared). **Corrección:** corregir los fixtures o
marcarlos explícitamente como “estado inicial no ideal” para no atribuir al
solver defectos de entrada. **Prioridad:** P2.

### M-08 — Validación incompleta de huecos

Una ventana sin `sill_mm` se ignora silenciosamente
(`validator.py:394-425`), y no se valida que el ancho/alto del hueco sea
coherente con el uso (solo con el muro). Un `door` sin `room_id` sí genera
error, pero un `window` sin antepecho no. **Corrección:** exigir `sill_mm` para
ventanas o tratar la ausencia como dato incompleto; validar dimensiones de uso.
**Prioridad:** P2.

### L-01 — `diversityFromPreviousMm` queda referido al orden de generación

Las alternativas se ordenan por score después de generarlas
(`solver.py:689`), pero `diversity_from_previous_mm` se calculó contra la
alternativa anterior en orden de generación (`solver.py:423-449`). En la UI
puede parecer que una alternativa se compara con la que ahora tiene delante y
no es así. **Corrección:** recalcular la diversidad tras ordenar o etiquetar
explícitamente la referencia. **Prioridad:** P3.

### L-02 — `profile` solo admite `balanced`

La API expone `profile` (`schemas.py:76-89`) pero solo acepta `balanced`; no
hay perfiles de funcionalidad, accesibilidad o mínima mudanza. **Corrección:**
eliminar el campo hasta que exista o implementar perfiles. **Prioridad:** P3.

### L-03 — El estado “sin muebles móviles” se comunica como calidad

`NO_ITEMS_IN_SCOPE` es `quality` (`candidates.py:822-829`) y no impide resolver.
Aunque se corrige H-02, conviene que sea un estado explícito y no un aviso
secundario. **Prioridad:** P3.

### L-04 — Un único mueble puede devolver `stay` y llamarse alternativa

En habitaciones con un solo mueble móvil, una alternativa sin cambio de pose es
legítima, pero el nombre/estado no la distingue de una redistribución real. La
UI debería mostrar “se mantiene la posición actual” y no venderla como una
propuesta nueva. **Prioridad:** P3.

## 8. Plan de corrección priorizado

### P0 — Antes de considerar M2 funcional

1. **C-01**: meter clearance y uso en el grafo de conflictos; validar
   zona-de-uso ↔ zona-de-uso; no publicar `complete` con violaciones duras.
2. **C-02**: zona de puerta a ancho completo, ambos lados, swing y `passage`;
   tests de los cuatro casos.
3. **C-03**: orientación `back`/`side`, frente al interior, y relaciones de
   grupo (cama-mesilla, mesa-sillas, sofá-mesa de centro).

### P1 — Fiabilidad y rendimiento

4. **H-01**: ventana como restricción dura/configurable.
5. **H-03**: validar geometría en import/save y aceptación.
6. **H-04**: alinear objetivo CP-SAT y score final; como mínimo, ranking
   funcional y no optimizar solo calidad local.
7. **H-05**: presupuesto de tiempo para candidatos, índice espacial y límites
   de conflictos; garantizar que `maxSolveSeconds` se respeta.
8. **H-06**: poda con ensanchamiento y reintento sin poda; no convertir
   factible en infeasible.
9. **H-02**: estado explícito para alcance sin muebles; no alternativa vacía.
10. **H-07**: hacer coherente `preserveRoomFunction` o retirarlo.
11. **H-08**: decisión de contrato sobre habitaciones irregulares; si se
    soportan, anclajes por segmento y validación poligonal completa.

### P2 — Calidad y contrato

12. **M-01**: implementar o retirar `keepItemsInRoom`.
13. **M-02**: diversidad exacta con rotación y habitación.
14. **M-03**: scoring local basado en pasillo real, no solo distancia a puerta.
15. **M-04**: capacidad en redistribute y con criterio funcional.
16. **M-05**: validación por alcance, no por toda la vivienda.
17. **M-06**: estados de parcial/timeout y reparto de tiempo.
18. **M-07**: corregir fixtures de ejemplo.
19. **M-08**: validación de antepecho y dimensiones de huecos.

### Criterios de aceptación propuestos

- 0 alternativas `complete` con solape de zona de uso o puerta/paso bloqueado
  en el alcance seleccionado, salvo que el usuario active explícitamente un
  modo permisivo.
- 0 ventanas bloqueadas por muebles por encima del antepecho en modo estricto.
- 0 camas/armarios con el frente fuera de la habitación.
- Grupos funcionales dentro de una distancia máxima configurable y en la misma
  habitación.
- `validate_plan` y `validate_plan_geometry` coherentes en import/save/accept.
- 50 muebles y 4000 candidatos por debajo del tiempo configurado, con
  cancelación y sin bloqueo del worker.
- La poda nunca convierte un caso factible en `INFEASIBLE` sin diagnóstico
  `SEARCH_PRUNED` y sin un reintento sin poda.
- Las 39 alternativas de las dos viviendas siguen siendo válidas en las
  comprobaciones duras actuales y no pierden determinismo.

### Tests que deben añadirse

- `clearance_overlap`, `door_shared_one_side`, `door_width_1600`,
  `passage_only`, `passage_blocked_with_door`, `window_tall`,
  `orientation_back_to_wall`, `empty_scope`, `preserve_room_function`,
  `pruning_false_infeasible`, `invalid_geometry_import` e
  `irregular_l_shape`.
- Tests de ambas viviendas con aserciones de:
  - 0 solapes de huella;
  - 0 bloqueados movidos;
  - 0 puertas/pasos bloqueados a ancho completo;
  - 0 ventanas bloqueadas en modo estricto;
  - orientación y grupos;
  - alternativas deterministas y completas.
- Test de regresión de rendimiento con 50 muebles.
- Test de API que rechace `OUT_OF_ROOM`, `ROOM_TYPE_INCOMPATIBLE` y
  `ROOM_NOT_RECTANGLE` en import/save.

## 9. Lo que ya funciona

- **Durezas geométricas básicas**: contención, solape de huellas, obstáculos
  fijos, bloqueados, techo, tipo de habitación, exactamente un candidato.
- **Intercambio completo**: en los dos swaps reales, todas las alternativas
  mueven todos los muebles móviles y mantienen los bloqueados.
- **Inviabilidad segura**: no se devuelven swaps parciales; los casos sin
  candidatos terminan en `infeasible` con diagnóstico.
- **Determinismo**: dos ejecuciones idénticas coinciden salvo `elapsedMs`.
- **Trazabilidad**: cada alternativa incluye movimientos, validación, score y
  estadísticas; el contrato es auditable.
- **Candidatos**: la generación es determinista, deduplica poses y registra
  rechazos con códigos (`DOOR_BLOCKED`, `OBSTACLE_COLLISION`, `OUT_OF_ROOM`).

## 10. Límites de esta auditoría

- No se ha ejecutado el solver contra la API/worker reales en esta fase; se ha
  usado la API pública de la librería, que es la misma que invoca el worker. Las
  pruebas de integración existentes ya cubren el camino API/worker.
- El checker independiente no modela la hoja de puerta con precisión
  milimétrica ni calcula rutas de circulación completas entre habitaciones;
  marca zonas conservadoras.
- No se ha evaluado estética, preferencias de usuario ni coste de mudanza.
- No se han modificado fixtures ni lógica de producción; los defectos de los
  planos de ejemplo se reportan como estado inicial.
- No se ha hecho commit ni push.

## 11. Conclusión

M1 dejó un motor **geométricamente seguro en lo que valida** y un aislamiento
E2E correcto. M2.1 muestra que la definición de “válido” sigue siendo demasiado
estrecha: el motor no garantiza que el mobiliario se pueda usar, que las puertas
y pasos queden libres en ambos lados, que las ventanas se vean o que los grupos
funcionales se mantengan. La corrección debe empezar por C-01, C-02 y C-03; sin
esos tres puntos, aumentar el número de alternativas o ajustar pesos solo hará
más convincentes distribuciones que siguen sin ser funcionales.
