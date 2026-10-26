# Estado de P2 — Motor geométrico

| Campo | Valor |
|---|---|
| Fecha | 2026-10-26 |
| Estado | Completado para el alcance P2 |
| Alcance | Geometría, validación estructural/geométrica y circulación |
| P3+ | P3 completado posteriormente; ver `P3-STATUS.md` |

## 1. Implementado

- Módulo independiente `spacemind_geometry` con Shapely 2 y coordenadas canónicas en milímetros.
- Huellas rectangulares de muebles con rotaciones 0/90/180/270.
- Área de habitación, área ocupada, área libre y ratio libre.
- Contención con tolerancia de pared configurable.
- Detección de solapes con tolerancia de área configurable y contacto de bordes permitido.
- Detección de colisiones con obstáculos fijos externos (`FixedObstacle`).
- Zonas de acceso de puertas y ventanas proyectadas hacia el interior de la habitación.
- Clearances direccionales de mobiliario (front/back/left/right), con fallback a defaults de catálogo.
- Validación de altura frente a techo y compatibilidad mueble–tipo de habitación.
- Regla de afinidad de pared y acceso a ventana como métricas de calidad.
- Circulación con rejilla configurable, BFS de conectividad, comprobación geométrica de anchura mediante erosión del espacio libre (`buffer(-min_aisle_mm/2)`) y pasillo mínimo conectado a las puertas.
- Restricciones duras y métricas de calidad separadas en el informe.
- Validación de muebles bloqueados contra un plano base: pose, dimensiones, habitación y presencia.
- Resultado estructurado con `rule_id`, código, severidad, entidades afectadas, medida, límite y explicación.
- Configuración provisional explícita: pared 10 mm, solape 1 mm², puerta 800×800 mm, pasillo 600 mm, ventana 300 mm y rejilla 50 mm.
- Plano de referencia `data/examples/apartment_8_rooms_reference.json`: 8 habitaciones y 28 muebles, **0 violaciones duras** y 29 avisos de calidad.
- Tests de contrato geométrico con fixture válido, validez del nuevo plano de referencia y regresión determinista sobre la vivienda P1.

## 2. Reglas cubiertas

Duras:

- R-GEOM-01 contención.
- R-GEOM-02 solapes y colisiones con obstáculos.
- R-GEOM-03 bloqueados inamovibles (cuando se aporta plano base).
- R-GEOM-05 acceso de puerta.
- R-GEOM-06 pasillo mínimo.
- R-GEOM-07 altura de mueble.
- R-GEOM-08 compatibilidad de estancia.
- R-GEOM-13 conectividad de circulación.
- R-GEOM-16 habitación rectangular.
- R-GEOM-17 dimensiones y rotación.

Calidad:

- R-GEOM-09 acceso a ventana.
- R-GEOM-10 afinidad de pared.
- R-GEOM-12 clearances direccionales.

Métricas de calidad: área libre, ratio libre, área transitable y ratio transitable.

## 3. Validaciones

| Comprobación | Resultado |
|---|---|
| `uv run ruff check .` | OK |
| `uv run ruff format --check .` | OK |
| `uv run mypy` | OK |
| `uv run pytest` | **72 passed** |
| Cobertura Python | **92 %** |
| `spacemind_geometry` | circulación 96 %, formas 88 %, validador 87 % |
| Docker build/up | OK; API/worker/migrate reconstruidos |
| Nuevo plano de referencia | Válido; **0 violaciones duras**, 29 avisos de calidad |
| Fixture P1 de regresión | Inválido; 22 violaciones duras y 51 de calidad detectadas |
| Ejecución P2 dentro del contenedor | Referencia: válida, 0 duras, 29 de calidad; P1: 22 duras / 51 de calidad |
| P0/P1 endpoints | Sin cambios; `/health`, `/ready` y web 200 |

Casos cubiertos: mueble válido, fuera y parcialmente fuera, tolerancia de contención, contacto, solape, tolerancia de solape, rotaciones, dimensiones, puerta bloqueada por mueble y por obstáculo, colisión con obstáculo fijo, ventana bloqueada como calidad, clearance ocupado como calidad, pasillo insuficiente, circulación bloqueada, mueble bloqueado movido y regresión determinista del plano P1.

## 4. Limitaciones y decisiones pendientes

- **El plano sintético P1 se conserva como fixture de regresión** con 22 violaciones duras y 51 de calidad conocidas; no es geométricamente válido bajo P2. El nuevo plano `apartment_8_rooms_reference.json` es la base válida de referencia.
- Las reglas R-GEOM-11 (agrupación funcional) y R-GEOM-15 (estancia no vacía) no se emiten como violaciones: no hay relaciones de catálogo ni umbral objetivo definidos todavía. R-GEOM-14 queda cubierta por la restricción de rotaciones del esquema.
- R-GEOM-04 (hash estructural) pertenece a P1/versionado y no se duplica en el motor geométrico.
- La circulación combina rejilla de 50 mm y BFS con una comprobación geométrica de anchura mediante buffer negativo; no se reporta el ancho continuo exacto, solo el cumplimiento del umbral. D-24 queda cerrada con esta aproximación geométrica.
- El swing de puerta no se modela como volumen; se valida la zona de acceso 800×800.
- `FixedObstacle` es una entrada de la librería, no una entidad persistida del plano.
- La integración del validador con API/worker es posterior; P2 no modifica endpoints ni persistencia.
- El nuevo fixture de referencia tiene 29 avisos de calidad (afinidad de pared/clearances); no invalidan el plano.

## 5. Estado

P2 completado para el motor geométrico independiente. No se implementó solver, generación de alternativas, jobs, IA ni editor. Se cierra con commit en `main`; no se hace push.
