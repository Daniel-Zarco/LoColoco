# Fase 3D-4 — Comparación de alternativas en 3D

| Campo   | Valor                                                                |
| ------- | -------------------------------------------------------------------- |
| Fecha   | 2026-11-04                                                           |
| Estado  | Completada y validada localmente                                     |
| Alcance | Comparación 2D/3D de la propuesta original y hasta tres alternativas |
| Stack   | Angular 21 + Three.js 0.180                                          |
| Backend | Sin cambios                                                          |
| Git     | Incluido en la publicación de M1                                     |

## 1. Resultado

El diálogo de generación incorpora una comparación visual 3D de la vivienda original y de las propuestas devueltas por el optimizador. La vista 2D sigue siendo la inicial y el usuario puede alternar a 3D cuando lo necesita.

La comparación:

- Reutiliza `proposedSnapshot` como fuente canónica de cada alternativa.
- Permite navegar entre el plano original y hasta tres propuestas.
- Mantiene visibles la selección, las puntuaciones, los diagnósticos, las advertencias y las acciones de aceptación.
- Conserva cámara, zoom y orientación al cambiar de propuesta.
- Resalta los muebles cuya posición u orientación cambia.
- Es estrictamente de solo lectura: no permite seleccionar, arrastrar, rotar ni bloquear muebles.
- Ofrece fallback a 2D si WebGL no está disponible.

## 2. Integración en el diálogo

El estado de comparación vive en `OptimizationDialogComponent`:

- `comparisonMode`: `2d` o `3d`; se reinicia a 2D al abrir, cerrar, aceptar o iniciar una nueva generación.
- `comparisonScene`: identifica el plano original o la alternativa seleccionada.
- `comparisonPlan`: resuelve el `PlanDocument` que debe mostrar el visor.
- `highlightIds`: deriva los muebles con movimientos distintos de `stay`.

El encabezado de la comparación incluye un selector 2D/3D y las pestañas:

- `Original`.
- `#1`, `#2` y `#3` según las alternativas disponibles.
- Cada pestaña muestra la puntuación de la propuesta.

Al seleccionar una pestaña de propuesta se actualiza también `OptimizationStore.selectedAlternativeId`, de modo que la puntuación, el diagnóstico y el diff visibles corresponden a la escena 3D. La pestaña `Original` no cambia la alternativa seleccionada.

## 3. Visor reutilizado en modo lectura

`Plan3dComponent` incorpora dos entradas:

- `readOnlyView`: desactiva selección y arrastre, mantiene órbita, pan, zoom, presets de cámara y modos de paredes.
- `highlightIds`: conjunto de muebles que deben mostrar el outline de cambio.

En modo lectura:

- `pointerdown` no inicia picking ni escritura en `PlanEditorStore`.
- El outline de selección se reutiliza para resaltar los muebles modificados.
- No se muestra la selección del editor principal.
- El teclado de cámara permanece activo.
- La etiqueta accesible y el fallback explican que la vista es de comparación.

El visor se carga con `@defer` y solo se monta al entrar en 3D. Al volver a 2D o cerrar el diálogo se destruye y se liberan renderer, controles, geometrías y texturas.

## 4. Cámara compartida y una sola escena

La comparación usa un único `Plan3dComponent`. Cambiar entre original y propuestas no crea un renderer por escena; actualiza el mismo modelo.

Para conservar la cámara:

- Se normalizó `structuralSignature` para ordenar habitaciones, muros, huecos y mobiliario por identificador.
- La firma incluye solo campos que afectan a la geometría.
- Los campos opcionales de huecos se normalizan a `null`.
- `roomId`, `locked` y la pose quedan fuera de la firma.
- Los cambios de orden, `null` frente a `undefined` y el intercambio de mobiliario entre estancias no fuerzan un rebuild.

Así, al pasar del original a una propuesta se actualizan las transformaciones de los grupos existentes y se conserva la cámara. El test E2E comprueba que el contador de rebuilds no aumenta al cambiar de pestaña y que sí aumentan las actualizaciones incrementales.

Si una propuesta cambiara la geometría estructural real, el visor reconstruye la escena y reajusta la cámara con el comportamiento existente.

## 5. Resaltado de cambios

- Se usan los movimientos de la alternativa seleccionada.
- Se excluyen los movimientos `stay`.
- El mismo conjunto se aplica al original y a la propuesta para que el usuario vea qué piezas cambian.
- El resaltado es visual y no modifica el snapshot ni el estado del editor.
- Los muebles bloqueados conservan su outline ámbar.
- El resaltado de comparación usa el outline verde petróleo existente.

## 6. Accesibilidad y fallback

- Selector 2D/3D con `aria-pressed`.
- Pestañas con nombres accesibles que incluyen el número y la puntuación visibles.
- Grupo de pestañas etiquetado como «Plano a comparar».
- Nota de solo lectura y cámara compartida.
- Canvas con etiqueta específica para comparación.
- Fallback 2D con botón «Volver a 2D».
- Se corrigió el contraste de etiquetas secundarias de puntuación y de las pestañas.
- Auditoría axe del escenario de comparación sin violaciones WCAG A/AA.

## 7. Rendimiento

- Un solo renderer para todas las propuestas comparadas.
- Sin rebuild al alternar entre original y propuestas con la misma estructura.
- Carga de Three.js diferida mediante el chunk `plan-3d-component`.
- Actualización incremental de poses y outlines.
- Destrucción del visor al volver a 2D o cerrar el diálogo.

Bundle de producción:

| Elemento          |       Raw | Transferencia |
| ----------------- | --------: | ------------: |
| Total inicial     | 344,19 kB |      87,31 kB |
| Visor 3D diferido | 583,39 kB |     124,67 kB |

El incremento inicial respecto a 3D-3 corresponde al selector, pestañas, estilos y lógica de comparación. Three.js sigue fuera del bundle inicial.

## 8. Validación ejecutada

| Comprobación                 | Resultado                                        |
| ---------------------------- | ------------------------------------------------ |
| Angular unitarias            | **125 tests passed**                             |
| Cobertura global             | **76,24 % statements**, **75,42 % líneas**       |
| Test específico del diálogo  | 2D inicial, pestañas 3D y cambio de escena       |
| Test de firma estructural    | Pose, bloqueo, `roomId`, orden y `null` estables |
| Test E2E MVP                 | Comparación 3D, cámara compartida y axe          |
| Playwright E2E               | **14 tests passed en 42,3 s**                    |
| Axe comparación 3D           | **0 violaciones**                                |
| Typecheck web y E2E          | Correcto                                         |
| ESLint                       | Correcto                                         |
| Build de producción          | Correcto                                         |
| Backend, API y base de datos | Sin cambios                                      |

El escenario E2E comprueba:

- La comparación arranca en 2D.
- El botón 3D monta el visor perezoso.
- El visor está en modo solo lectura.
- Hay resaltados de cambios.
- Existen pestañas para original y todas las propuestas.
- La propuesta activa es la seleccionada.
- Cambiar a original no reconstruye la escena.
- Volver a 2D restaura las previews 2D.
- La aceptación posterior mantiene el flujo y el versionado existentes.

## 9. Evidencias

| Archivo                                              | Contenido                                           |
| ---------------------------------------------------- | --------------------------------------------------- |
| `evidence/3d-phase4/01-comparacion-2d.jpg`           | Diálogo con comparación 2D inicial y selector 2D/3D |
| `evidence/3d-phase4/02-comparacion-3d-propuesta.jpg` | Propuesta #1 en 3D con cambios resaltados           |
| `evidence/3d-phase4/03-comparacion-3d-original.jpg`  | Plano original en 3D con cámara equivalente         |
| `evidence/3d-phase4/04-comparacion-3d-movil.jpg`     | Comparación 3D en viewport móvil                    |

## 10. Limitaciones

- La comparación 3D es de solo lectura.
- No se sincroniza la cámara con el editor principal ni con las previews 2D.
- No se implementa catálogo GLB, LOD ni instancing.
- No se añaden gizmos de rotación libre.
- No se modifica el backend, el optimizador, los contratos ni la base de datos.
- La vista 2D sigue siendo el fallback y la vista inicial.

## 11. Conclusión

3D-4 añade la comparación visual que faltaba entre el plano original y las alternativas reales del optimizador, sin duplicar estado ni introducir un renderer por propuesta. La reutilización del snapshot canónico, el modo de solo lectura y la firma estructural normalizada permiten una comparación fluida, accesible y coherente con el flujo de aceptación existente.
