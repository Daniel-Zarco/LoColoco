# Fase 3D-3 — Edición interactiva del mobiliario

| Campo   | Valor                                                                    |
| ------- | ------------------------------------------------------------------------ |
| Fecha   | 2026-11-04                                                               |
| Estado  | Completada y validada localmente                                         |
| Alcance | Selección, arrastre, rotación, bloqueo, sincronización 2D/3D y undo/redo |
| Stack   | Angular 21 + Three.js 0.180                                              |
| Backend | Sin cambios                                                              |
| Git     | Publicado en `main`                                                      |

## 1. Resultado

La vista 3D pasa de visor a editor de mobiliario: permite seleccionar piezas con raycasting, arrastrarlas sobre el suelo, rotarlas en incrementos de 90°, bloquearlas y desbloquearlas, y editar sus dimensiones desde el inspector existente.

Todas las operaciones reutilizan `PlanEditorStore`. El estado es el mismo en 2D y 3D, por lo que selección, posición, rotación, bloqueo, undo/redo y cambios sin guardar se conservan al alternar vistas. No se crea ninguna versión hasta pulsar **Guardar versión**.

## 2. Selección 3D

- Raycasting recursivo sobre el grupo de mobiliario, incluyendo submeshes.
- Cada grupo lleva `userData.furnitureId`.
- Los outlines de selección y bloqueo tienen `raycast` desactivado para no interferir con el picking.
- La selección se escribe directamente en `PlanEditorStore.selectFurniture`.
- El inspector existente se muestra también en 3D.
- Outline de selección en verde petróleo.
- Outline ámbar para muebles bloqueados.
- Los muebles bloqueados se seleccionan, pero no se mueven ni rotan.

## 3. Arrastre

- Solo con pointer primario y botón izquierdo.
- Se usa un plano horizontal `y = 0` para convertir el puntero a coordenadas de mundo.
- La conversión a milímetros canónicos reutiliza `planToWorld` y la relación inversa `xMm = x * 1000`, `yMm = z * 1000`.
- Se calcula el offset entre el punto de impacto y el centro del mueble para evitar saltos al iniciar el arrastre.
- El movimiento se delega en `beginDrag` / `dragTo` / `endDrag`.
- `dragTo` conserva el ajuste de 50 mm, los límites del plano y las reglas existentes.
- La altura visual y la geometría del mueble no cambian.
- Umbral de 4 px antes de comenzar a mover para evitar desplazamientos accidentales por un clic.
- Durante el arrastre se desactivan temporalmente los controles orbitales.
- Un arrastre cancelado restaura el estado inicial.

## 4. Rotación y bloqueo

- Rotación de 90° mediante los controles del inspector.
- Bloqueo/desbloqueo mediante el botón existente del inspector.
- Atajos existentes conservados: flechas para mover, `R` para rotar, `L` para bloquear/desbloquear, `Ctrl+Z` / `Ctrl+Shift+Z` para undo/redo.
- Los atajos de cámara del `OrbitControls` se desactivan cuando hay un mueble seleccionado para no competir con la edición.
- Los muebles bloqueados no se mueven ni rotan desde 3D.

## 5. Sincronización y validación

- 2D y 3D comparten el mismo `PlanEditorStore` y el mismo `PlanDocument`.
- Los identificadores, medidas, posiciones y rotaciones se conservan.
- La validación local existente se reutiliza al finalizar el movimiento: límites, solapes y altura.
- La validación definitiva sigue en el servidor.
- Guardar crea una versión nueva; el simple movimiento no crea versiones.
- El guardado de cambios y los avisos se reflejan en ambas vistas.

## 6. Rendimiento

La escena no se reconstruye durante el arrastre. Se calcula una firma estructural de habitaciones, muros y metadatos del mobiliario; si solo cambia la pose, se actualizan únicamente los grupos afectados.

| Métrica                                                    |                               Valor |
| ---------------------------------------------------------- | ----------------------------------: |
| Rebuilds durante selección + arrastre + rotación + bloqueo |       **1** (solo la carga inicial) |
| Actualizaciones incrementales de mobiliario                | **14** en la secuencia de evidencia |
| Draw calls estables                                        |                             **236** |
| Triángulos                                                 |                          **21 856** |
| Geometrías en memoria                                      |                             **104** |
| Texturas en memoria                                        |                               **4** |
| Construcción inicial de escena                             |                          **~21 ms** |
| Carga 3D hasta primer render                               |                         **~559 ms** |
| FPS desktop headless                                       |                             **~60** |
| FPS móvil headless                                         |                             **~60** |

Bundle actual:

| Elemento                       |       Raw | Transferencia |
| ------------------------------ | --------: | ------------: |
| Total inicial                  | 336,18 kB |      85,79 kB |
| Chunk lazy `plan-3d-component` | 581,55 kB |     124,12 kB |

El shadow map se actualiza cuando cambia la pose o el modo de paredes, y permanece estático mientras solo se navega con la cámara.

## 7. Validación ejecutada

| Comprobación                   | Resultado                                             |
| ------------------------------ | ----------------------------------------------------- |
| Angular unitarias              | **124 tests passed**                                  |
| Cobertura global               | **76,45 % statements**, **75,64 % líneas**            |
| Mobiliario procedural          | **95,58 % statements**                                |
| Servicio de escena             | **96,51 % statements**                                |
| Helpers de interacción 3D      | **92,85 % statements**                                |
| Playwright E2E                 | **14 passed** en **39,3 s**                           |
| Axe WCAG A/AA                  | 0 violaciones                                         |
| ESLint / Prettier / TypeScript | OK                                                    |
| Build Angular                  | OK                                                    |
| Docker                         | Web reconstruida y healthy en `http://localhost:8080` |
| `npm audit --omit=dev`         | 0 vulnerabilidades de producción                      |

La suite E2E cubre selección 3D, inspector, arrastre, rotación, bloqueo, undo/redo, sincronización con 2D, guardado explícito, selección táctil en móvil, reubicación de la toolbar sobre el inspector móvil y alternativa 2D sin WebGL. Los tests unitarios cubren conversión mundo → milímetros, offset de arrastre, umbral clic/arrastre, firma estructural, picking de submeshes y detección de cambios de huella.

## 8. Evidencias

Capturas finales optimizadas en `docs/evidence/3d-phase3/`:

- [`3d3-desktop-selected.jpg`](evidence/3d-phase3/3d3-desktop-selected.jpg)
- [`3d3-desktop-moved.jpg`](evidence/3d-phase3/3d3-desktop-moved.jpg)
- [`3d3-desktop-locked.jpg`](evidence/3d-phase3/3d3-desktop-locked.jpg)
- [`3d3-desktop-2d-synced.jpg`](evidence/3d-phase3/3d3-desktop-2d-synced.jpg)
- [`3d3-tablet-selected.jpg`](evidence/3d-phase3/3d3-tablet-selected.jpg)
- [`3d3-mobile-selected.jpg`](evidence/3d-phase3/3d3-mobile-selected.jpg)

## 9. Limitaciones

- El picking se limita al grupo de mobiliario; no se editan muros, puertas, ventanas ni suelos.
- No hay gizmos de rotación libre ni escala: la rotación es de 90° y las dimensiones se editan en el inspector.
- En táctil, el arrastre de mobiliario ocupa un dedo; para gestos de cámara conviene iniciar en una zona vacía.
- En móvil, el inspector sigue ocupando una hoja inferior; la toolbar de cámara se reubica por encima para no solaparse.
- Los muebles bloqueados muestran outline ámbar; al estar seleccionados comparten espacio con el outline verde de selección.
- No se implementa edición 3D de estructura, importación de planos, IA ni modelos externos.
- No se modifican backend, API, PostgreSQL, contratos ni optimizador.

## 10. Conclusión

3D-3 completa la edición interactiva sobre el estado canónico compartido. El usuario puede trabajar indistintamente en 2D o 3D, manteniendo validaciones, undo/redo y el flujo de guardado explícito, con actualizaciones incrementales que evitan reconstruir la escena durante el movimiento.
