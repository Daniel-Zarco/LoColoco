# Comportamiento del modo intercambio

| Campo   | Valor                                                          |
| ------- | -------------------------------------------------------------- |
| Fecha   | 2026-11-17                                                     |
| Alcance | Intercambio entre exactamente dos habitaciones                 |
| Estado  | Corregido y validado                                           |
| Backend | Sin cambios de contrato; cambio interno en candidatos y CP-SAT |

## 1. Regla de negocio

Al seleccionar las habitaciones **A** y **B**:

- Todo mueble **no bloqueado** cuya habitación original sea **A** termina en **B**.
- Todo mueble **no bloqueado** cuya habitación original sea **B** termina en **A**.
- Todo mueble **bloqueado** permanece en su habitación y pose originales.
- La regla se aplica a todas las categorías: camas, armarios, mesas, asientos, sanitarios y electrodomésticos.
- Se conservan IDs, catálogo, etiqueta, dimensiones, altura y estado de bloqueo.
- Solo pueden cambiar la habitación asignada, el centro y la rotación.
- No se eliminan, duplican ni sustituyen muebles.
- No existe un “intercambio parcial”: si un mueble no puede colocarse en la habitación contraria, el resultado es inviable.

## 2. Causa raíz

El comportamiento anterior procedía de dos decisiones combinadas:

1. En modo `swap`, la generación de candidatos creaba posiciones para cada mueble en **ambas** habitaciones seleccionadas.
2. CP-SAT solo imponía capacidad por habitación, conflictos y “exactamente un candidato por mueble”. No existía una restricción de habitación destino.

Por tanto, el solver podía elegir candidatos de la habitación original si mejoraban la puntuación. El resultado era un intercambio parcial: algunos muebles cambiaban de habitación y otros se quedaban, pudiendo vaciar o concentrar estancias.

## 3. Implementación corregida

### 3.1 Candidatos

En `generate_candidates`:

- `redistribute`: cada mueble genera candidatos solo en su habitación original.
- `swap`: cada mueble genera candidatos **solo en la otra habitación seleccionada**.

No se generan candidatos en la habitación de origen para los muebles móviles del intercambio.

### 3.2 CP-SAT

Además de `AddExactlyOne` por mueble, el modelo añade una restricción de destino:

- Para cada mueble de A, al menos un candidato de B debe estar seleccionado.
- Para cada mueble de B, al menos un candidato de A debe estar seleccionado.

Combinada con “exactamente uno”, la habitación destino queda fijada. La capacidad, colisiones, puertas, circulación, alturas y compatibilidad siguen siendo restricciones duras.

### 3.3 Postcondición

Antes de publicar una alternativa se comprueba de nuevo que todos los muebles móviles seleccionados están en la habitación contraria. Si la comprobación falla, la alternativa se descarta con diagnóstico `INVALID_SOLUTION`.

### 3.4 Bloqueados

Los muebles bloqueados:

- No entran en el conjunto de muebles móviles.
- No reciben candidatos.
- No aparecen como movimientos de intercambio.
- Se conservan en el snapshot con la misma habitación y pose.

### 3.5 Inviabilidad

Si un mueble no tiene candidatos en la habitación destino, el conjunto de candidatos no está listo y el solver devuelve:

- Estado `infeasible`.
- Motivo `NO_CANDIDATES`.
- Diagnóstico `ITEM_NO_CANDIDATES` con el mueble afectado.
- Cero alternativas.

Si el modelo CP-SAT no encuentra una asignación completa, devuelve `INFEASIBLE` y cero alternativas. Nunca se degrada a redistribución ni se devuelve un intercambio parcial como correcto.

### 3.6 Varias alternativas

Las propuestas 1 a 3 comparten exactamente el mismo conjunto de muebles intercambiados y las mismas habitaciones destino. Solo varían posiciones, rotaciones y diversidad geométrica. Si no se pueden generar tres, se devuelven las completas encontradas y el resultado se marca `partial` o `infeasible` según corresponda; cada alternativa publicada sigue siendo un intercambio completo.

## 4. Serialización y aceptación

- `proposedSnapshot` contiene todos los muebles originales, con `roomId` actualizado para los móviles y sin cambios para bloqueados.
- Los `moves` de una alternativa de intercambio usan `moveType = "swap"` para cada mueble móvil seleccionado.
- La UI compara y muestra esos movimientos.
- La aceptación crea una versión hija con el snapshot completo.
- El E2E comprueba las asignaciones en la respuesta de alternativas y de nuevo en la versión aceptada.

## 5. Ejemplo antes/después

Intercambio entre `room_bed_1` y `room_bed_2` con el plano de ejemplo:

| Mueble           | Antes        | Después      | Bloqueado |
| ---------------- | ------------ | ------------ | --------- |
| `f_bed_2`        | `room_bed_2` | `room_bed_1` | No        |
| `f_nightstand_2` | `room_bed_2` | `room_bed_1` | No        |
| `f_wardrobe_2`   | `room_bed_2` | `room_bed_1` | No        |
| `f_dresser_2`    | `room_bed_2` | `room_bed_1` | No        |
| `f_nightstand_1` | `room_bed_1` | `room_bed_2` | No        |
| `f_dresser_1`    | `room_bed_1` | `room_bed_2` | No        |
| `f_bed_1`        | `room_bed_1` | `room_bed_1` | Sí        |
| `f_wardrobe_1`   | `room_bed_1` | `room_bed_1` | Sí        |

Las posiciones y rotaciones de los móviles pueden cambiar. Las dimensiones, IDs, catálogo, etiqueta y bloqueo no.

## 6. Pruebas

- `tests/unit/test_solver_swap.py`
  - Intercambio completo con muebles de varios tipos.
  - Camas móviles intercambiadas.
  - Bloqueados inmóviles.
  - Sin pérdida, duplicación ni retención.
  - IDs, dimensiones, catálogo, etiqueta y bloqueo conservados.
  - Inviabilidad por falta de candidatos sin alternativas parciales.
  - Regresión de redistribución de una habitación.
- `tests/unit/test_solver_candidates.py`
  - Candidatos de swap solo en la habitación contraria.
  - Incompatibilidad de tipos lleva a inviabilidad.
- `tests/unit/test_solver_optimization.py`
  - Tres alternativas completas cuando son posibles.
- `tests/integration/test_redistributions_api.py`
  - Worker real, serialización, snapshot y `moveType = swap`.
- `e2e/mvp-flow.spec.ts`
  - Intercambio de los dos dormitorios del plano de ejemplo.
  - Verificación de IDs, dimensiones y habitaciones destino antes de aceptar.
  - Verificación del snapshot de la versión aceptada.

## 7. Limitaciones

- Un intercambio completo puede ser inviable si los muebles no caben, chocan, bloquean puertas o incumplen compatibilidad de tipo.
- En ese caso se devuelve diagnóstico y no una solución parcial.
- Los bloqueos solicitados en el job se aplican antes de generar candidatos.
- No se modifican contratos públicos ni la geometría del plano.

## 8. Validación ejecutada

| Comprobación                              | Resultado                     |
| ----------------------------------------- | ----------------------------- |
| Python unitarias, contratos e integración | **126 tests passed**          |
| Angular unitarias                         | **126 tests passed**          |
| Playwright E2E                            | **15 tests passed en 53,8 s** |
| Axe WCAG A/AA                             | **0 violaciones**             |
| Typecheck, ESLint, Prettier y build       | Correcto                      |
