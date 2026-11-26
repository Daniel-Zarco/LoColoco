# M1 — Auditoría técnica y estabilización

Fecha: 2026-11-26
Alcance: 8 incidencias observadas en el editor 2D/3D + mejora visual de la cabecera.
Restricciones respetadas: sin rediseño general, sin catálogo/importación/IA y sin borrar proyectos de usuario. La publicación se realizó en el commit de cierre de M1.

## 1. Resumen ejecutivo

Se corrigieron las ocho incidencias con cambios acotados en frontend, configuración E2E y datos de evidencia:

- E2E queda aislado en un stack Compose propio (`locoloco_e2e_test`, `environment=e2e`, puertos 8090/8001/5434) y Playwright bloquea cualquier entorno que no sea `e2e`.
- Los vanos 2D ya no se dibujan fuera del perímetro: se eliminó un doble desplazamiento de `offsetMm` y las hojas de puerta respetan bisagra, lado y ángulo.
- Las capas Muros/Puertas y ventanas/Mobiliario se aplican también en 3D; Rejilla se marca como exclusiva de 2D y los modos de pared quedan subordinados a la capa Muros.
- El aviso «El mueble sobresale de Cocina» era legítimo. La causa era que el editor limitaba el arrastre al plano completo y rotaba sin recentrar. Ahora el mobiliario se mantiene dentro de su habitación; la validación no se ha desactivado.
- Los vanos abiertos salón-cocina ya no generan hojas marrones: solo se dibuja hoja cuando el hueco declara `swing`.
- La generación de alternativas funciona directamente desde 3D mediante el CTA de cabecera, sin duplicar controles.
- El aviso de generación se integró en la barra flotante y se reserva su altura, evitando que tape mobiliario.
- Se limpian estados residuales al cambiar proyecto/plano/versión y se bloquea el cambio mientras hay una generación en curso.
- La cabecera se rediseñó como una única barra sans-serif sin marca textual, con selectores integrados, 2D/3D destacado, indicador de conexión con tooltip accesible y CTA principal «Optimizar distribución». «LoColoco» permanece en el título y metadatos del navegador.

## 2. Incidencia 1 — Proyectos de prueba en la base de desarrollo

### Causa raíz

`playwright.config.ts` apuntaba por defecto a `http://127.0.0.1:8080` (stack de desarrollo). nginx proxya `/api/v1` a `api:8000` y este usa `spacemind` en el volumen `spacemind_postgres_data`. Cada spec crea proyectos reales vía API, no hay teardown y la API no tiene endpoint de borrado. Los triggers de inmutabilidad de `plan_versions`, `rooms`, `walls`, `openings` y `furniture_instances` impiden limpiar con un `DELETE` normal.

### Inventario existente (solo lectura, sin borrar)

| Grupo                                                                        | Proyectos |
| ---------------------------------------------------------------------------- | --------: |
| Playwright P7 (`P7 E2E*`)                                                    |       311 |
| Playwright 3D (`3D Fase 1`, `3D edición`, `3D sin WebGL`, `3D táctil`)       |        81 |
| Playwright ejemplos (`Ejemplos E2E*`)                                        |        11 |
| Evidencia / benchmarks manuales                                              |        37 |
| Smoke manual anterior                                                        |         5 |
| **Artefactos de prueba**                                                     |   **445** |
| Seed legítimo `Viviendas de ejemplo` (antes `Viviendas de ejemplo LoColoco`) |         1 |
| **Total**                                                                    |   **446** |

También hay 4 planos huérfanos (sin proyecto), 506 planes y 631 versiones. **No se eliminó ningún dato.** El inventario reproducible está en `scripts/m1-test-projects-report.sql`.

### Corrección

- `docker-compose.e2e.yml`: stack independiente `locoloco-e2e`, base `locoloco_e2e_test`, usuario `locoloco_e2e`, volumen `locoloco_e2e_postgres_data`, puertos 5434/8001/8090 y `LOCOLOCO_ENVIRONMENT=e2e`.
- `e2e/support/global-setup.ts`: Playwright falla si `/api/v1/meta` no devuelve `environment=e2e`.
- `scripts/e2e.ps1`: arranca el stack, limpia la BD E2E, ejecuta preflight y lanza Playwright.
- `scripts/e2e-db-reset.sql`: `TRUNCATE` con guardas de base y usuario; solo puede ejecutarse contra `locoloco_e2e_test`.
- `scripts/e2e-preflight.mjs`: exige entorno `e2e` y 0 proyectos antes de sembrar.
- `playwright.config.ts` usa 8090 por defecto y registra el global setup.
- `package.json`: `e2e:test:isolated`, `e2e:stack:up`, `e2e:stack:down`, `e2e:stack:reset-db`, `e2e:stack:destroy`.
- README actualizado.

Los 445 proyectos históricos se inventariaron y respaldaron primero; su eliminación autorizada, junto con 4 planos huérfanos, se ejecutó después mediante una transacción verificada (ver sección 17). La base de desarrollo queda con 1 proyecto legítimo.

## 3. Incidencia 2 — Vanos y líneas fuera del perímetro

### Causa raíz

El grupo SVG de cada hueco ya se trasladaba al centro del vano (`openingCenter`), pero el rect y la hoja usaban de nuevo `opening.offsetMm`, medido desde el inicio del muro. El desplazamiento real era `offset + width / 2`.

Ejemplos medidos:

- `window_kitchen_north` (Vivienda moderna): intervalo correcto 9.400–11.800 mm; dibujado 20.000–22.400 mm.
- `window_bath_1_east` (vivienda de referencia): dibujada más allá del final del muro.
- `door_hall_main`: hoja 1.000 mm por debajo de la fachada sur.

Además, la hoja ignoraba `swing.side` y `swing.angleDeg`, por lo que puertas interiores podían abrirse hacia fuera.

### Corrección

- `plan-canvas.component.html`: el rect se dibuja centrado (`x = -width / 2`).
- `plan-canvas.component.ts`: la hoja se calcula en coordenadas locales al centro, con bisagra, ángulo y signo interior/exterior a partir del centroide de la habitación servida. `swing` ausente ⇒ sin hoja.
- `plan-canvas.component.spec.ts`: pruebas de centrado y apertura hacia la habitación.

No se modificaron los JSON canónicos ni el contrato.

## 4. Incidencia 3 — Capas incoherentes entre 2D y 3D

### Causa raíz

`LayerState` solo lo consumía el canvas 2D. El 3D construía siempre muros, huecos y mobiliario, y usaba un `wallMode` local sin relación con la capa Muros. Rejilla y ajuste se mostraban como si afectaran a 3D.

### Corrección

- 3D lee `store.layers()` y aplica visibilidad a mobiliario y huecos.
- `layers.walls` es la capa maestra dentro de `updateWallModes`, porque el render loop reimpone visibilidad cada frame.
- Al ocultar huecos se reconstruye el 3D con muros sólidos (`buildWall3d(..., includeOpenings=false)`).
- El picking 3D ignora el mobiliario oculto y se limpia la selección.
- Los modos de pared se deshabilitan si la capa Muros está apagada.
- El panel de capas etiqueta el ámbito: `2D · 3D` para Muros/Puertas y ventanas/Mobiliario/Ajuste, `Solo 2D` para Rejilla. La rejilla se deshabilita en 3D.
- El toolbar 3D separa visiblemente «Cámara» y «Paredes» (exclusivos de 3D).
- El visor expone `data-layer-walls/openings/furniture` para diagnóstico y E2E.

Pruebas: unitarias de geometría/escena y E2E «sincroniza las capas aplicables entre 2D y 3D».

## 5. Incidencia 4 — Aviso «El mueble sobresale de Cocina»

### Causa raíz

El aviso era correcto. Ningún fixture ni versión de la base tenía mobiliario de Cocina fuera de la habitación en su estado inicial. El estado inválido aparecía al editar porque:

- `clampCenter()` limitaba el arrastre al contorno del plano completo, no al de la habitación.
- `rotateSelected()` cambiaba la huella (p. ej. 1.200×600 → 600×1.200) sin recentrar, sacando encimeras y fregaderos que estaban a ras de pared.
- Las flechas del teclado podían sacar un mueble a ras con un solo paso.

### Corrección

- `clampCenter()` usa los bounds de la habitación del mueble.
- `rotateSelected()` recalcula el centro con la nueva rotación.
- La validación `furnitureInsideRoom`, la tolerancia de 10 mm y el aviso siguen intactos.
- Pruebas: arrastre y rotación quedan dentro; un plano persistido con mobiliario fuera sigue mostrando `OUTSIDE_ROOM`.

## 6. Incidencia 5 — Vanos salón-cocina como puertas cerradas

### Causa raíz

`opening_living_kitchen` y `opening_kitchen_living` están declarados como `kind: "door"` sin `swing`. El 3D dibujaba hoja marrón para todo `door`, y el 2D una línea fantasma. El contrato permite `door` sin `swing`, y el validador P2 cuenta los `door` como circulación; cambiar a `passage` sin ajustar el validador habría provocado `NO_DOOR_ACCESS`.

### Corrección mínima

- 2D y 3D dibujan hoja solo si existe `swing`.
- Un `door` sin `swing` se representa como vano abierto: sin hoja y con estilo de paso en 2D, solo marco en 3D.
- No se cambió el JSON ni el validador. Se conserva la semántica de circulación y desaparecen las hojas/obstáculos visuales inexistentes.

Queda como deuda opcional convertir esos dos huecos en `passage` y ampliar el validador para contabilizarlos como circulación; requeriría cambios de dominio y pruebas P2.

## 7. Incidencia 6 — Generar alternativas desde 3D

- El CTA «Optimizar distribución» vive en la cabecera, visible en 2D y 3D.
- Se eliminó el botón duplicado «Generar distribuciones» del lienzo.
- Mantiene `optimization.canStart()` y el motivo de bloqueo.
- E2E nuevo: selecciona habitaciones en 2D, entra en 3D, abre el optimizador, ejecuta swap con worker real y obtiene alternativas sin volver a 2D.

## 8. Incidencia 7 — Controles, avisos y cámara

- El aviso de bloqueo de generación se movió dentro de la barra flotante. El ajuste del plano mide la barra completa, por lo que ya no queda mobiliario debajo del aviso.
- La prueba de área segura se ejecuta a 1440×900, 768×1024 y 390×844 y comprueba etiquetas, mobiliario, toolbar, dock e inspector.
- El toolbar 3D no tapa el modelo ni el inspector móvil; se añadieron capturas de tablet y móvil.
- Los avisos del editor siguen siendo toasts flotantes descartables; no tapan controles, aunque pueden solaparse transitoriamente con el plano.

## 9. Incidencia 8 — Estados residuales

- `PlanEditorStore.documentEpoch` se incrementa solo al cargar un documento (no al guardar/aceptar).
- 2D reinicia zoom, pan, punteros y gestos al cambiar de documento; `suppressClick` se libera también en `pointercancel`.
- El panel de espacios recupera el estado por defecto según viewport.
- 3D reinicia `wallMode` y cancela arrastres al cambiar de documento.
- `OptimizationStore.resetForContextChange()` limpia diálogo, job, alternativas, errores y polling en cambios de proyecto/plano/versión/recarga/demo.
- `confirmDiscard` bloquea el cambio si hay una generación en curso y muestra un aviso.
- El diálogo de optimización resetea comparación al abrirse y el header/main quedan `inert` mientras está abierto.
- Se limpian `message`/`error` residuales en cargas y demo.
- Al cambiar de vista se conservan selección, capas y zoom/pan 2D; al volver a entrar en 3D la cámara y el modo de paredes se recrean.
- Pruebas: unitarias de workspace y E2E de capas/3D.

## 10. Cabecera M1 (mejora visual)

- Cabecera sin marca textual: se eliminó «LoColoco» y su contenedor, sin icono, logotipo ni subtítulo sustituto. El nombre se conserva en el `<title>` y en la meta description de `index.html`.
- Una única cabecera petróleo compacta: selectores PROYECTO/PLANO integrados, 2D/3D, indicador de conexión, estado, versión, guardar, historial, optimizar y menú. Los controles comienzan en el borde izquierdo y absorben el espacio liberado.
- Selectores nativos estilizados (`appearance: none`, etiqueta interna, chevron propio y dropdown oscuro), con foco visible y sin perder accesibilidad nativa.
- 2D/3D con mayor tamaño y estado activo menta; «Optimizar distribución» es el CTA principal en menta con texto petróleo.
- «API conectada» sustituido por un punto de estado con tooltip accesible (hover y foco), `aria-label` y `aria-describedby`.
- Responsive: **73 px** en escritorio (1920/1440), **121 px** en tablet (768) y **158 px** en móvil (390); sin overflow horizontal.
- En móvil, la primera fila agrupa vista, estado, versión, historial, menú y conexión; la segunda los selectores; la tercera guardar y optimizar.
- Los avisos de workspace aparecen como una fila compacta bajo la cabecera solo mientras existen; no tapan el inspector.
- Sin controles nuevos ni backend modificado.

## 11. Validaciones ejecutadas

| Comprobación                   | Resultado                                                                                       |
| ------------------------------ | ----------------------------------------------------------------------------------------------- |
| Angular unitarias              | **138 tests passed** (16 archivos)                                                              |
| Playwright E2E (stack aislado) | **17 passed** en **1,0 min**                                                                    |
| Axe WCAG A/AA                  | **0 violaciones** a 1920×1080, 1440×900, 768×1024 y 390×844; también en editor y diálogo E2E    |
| Python unitarias/contrato      | **107 passed**, 25 integración omitidas sin URL                                                 |
| Python integración             | **25 passed** con `locoloco_test`                                                               |
| Ruff check / format            | OK (115 archivos)                                                                               |
| mypy                           | OK (44 archivos)                                                                                |
| ESLint / Prettier              | OK                                                                                              |
| TypeScript app / E2E           | OK                                                                                              |
| Build Angular                  | OK; 356,13 kB inicial / 89,66 kB transfer                                                       |
| Docker desarrollo              | db/api/worker/web healthy en 8080/8000/5433                                                     |
| Docker E2E                     | db/api/worker/web healthy en 8090/8001/5434, `environment=e2e`                                  |
| Base de desarrollo             | Antes **446 proyectos / 506 planos / 631 versiones**; después **1 / 2 / 4**                     |
| Limpieza                       | 445 proyectos test + 4 planos huérfanos eliminados; 1 proyecto legítimo conservado              |
| Backup                         | Dump custom verificado por checksum y restauración; ver `docs/evidence/m1-backup/manifest.json` |
| Inventario                     | 445 proyectos de prueba + 4 planos huérfanos en `docs/evidence/m1-inventory/`                   |
| Seed                           | Dos ejecuciones: la primera añade v2 a cada vivienda; la segunda no crea nada                   |
| Residuos E2E                   | 0: la base de desarrollo siguió con 1 proyecto / 2 planos / 4 versiones                         |

Comandos principales:

```powershell
npm run e2e:stack:up
npm run e2e:test:isolated
npm run web:test
npm run lint:js
npm run format:js:check
npm run typecheck:js
npm run typecheck:e2e
npm run web:build
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m ruff format --check .
.venv\Scripts\python.exe -m mypy
.venv\Scripts\python.exe -m pytest
$env:LOCOLOCO_TEST_DATABASE_URL = 'postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5433/locoloco_test'
.venv\Scripts\python.exe -m pytest -m integration
```

## 12. Evidencias

### Cabecera

- Antes (cabecera original): `docs/evidence/m1-header/before-desktop-2d.jpg`, `before-desktop-3d.jpg`, `before-tablet.jpg`, `before-mobile.jpg`.
- Iteraciones descartadas: `docs/evidence/m1-header/discarded-fraunces-*.jpg` y `discarded-wordmark-*.jpg`.
- Final sin marca textual: `docs/evidence/m1-header/header-final-1920.jpg`, `header-final-1440.jpg`, `header-final-1440-3d.jpg`, `header-final-768.jpg`, `header-final-390.jpg`.

### Auditoría funcional (Vivienda moderna)

- Antes: `docs/evidence/m1-audit/before-casa-2d-desktop.jpg`, `before-casa-3d-desktop.jpg`, `before-casa-2d-tablet.jpg`, `before-casa-2d-mobile.jpg`.
- Después: `docs/evidence/m1-audit/after-casa-2d-desktop.jpg`, `after-casa-2d-capas-desktop.jpg`, `after-casa-3d-desktop.jpg`, `after-casa-2d-tablet.jpg`, `after-casa-3d-tablet.jpg`, `after-casa-2d-mobile.jpg`, `after-casa-3d-mobile.jpg`.
- Capturas tomadas con Chrome headless contra la imagen Docker final.

## 13. Archivos modificados

Frontend:

- `apps/web/src/app/features/plan-editor/plan-canvas.component.{ts,html,css,spec.ts}`
- `apps/web/src/app/features/plan-editor/plan-editor.component.{ts,html,css,spec.ts}`
- `apps/web/src/app/features/plan-editor/plan-editor.store.{ts,spec.ts}`
- `apps/web/src/app/features/plan-editor/room-picker.component.{ts,html,css}`
- `apps/web/src/app/features/plan-3d/plan-3d.component.{ts,html,css}`
- `apps/web/src/app/features/plan-3d/plan-3d-geometry.{ts,spec.ts}`
- `apps/web/src/app/features/plan-3d/plan-3d-scene.service.{ts,spec.ts}`
- `apps/web/src/app/features/plan-workspace/workspace.store.{ts,spec.ts}`
- `apps/web/src/app/features/plan-workspace/optimization.store.ts`
- `apps/web/src/app/features/plan-workspace/optimization-dialog.component.ts`
- `apps/web/src/app/features/plan-workspace/workspace-bar.component.{ts,html,css,spec.ts}`
- `apps/web/src/app/core/api/api.models.ts`
- `apps/web/src/styles.css`
- `libs/python/locoloco_domain/src/locoloco_domain/entities.py`
- `libs/python/locoloco_persistence/src/locoloco_persistence/models.py`
- `migrations/versions/e6f7a8b9c0d1_m1_project_provenance.py`

E2E e infraestructura:

- `docker-compose.e2e.yml`
- `playwright.config.ts`
- `package.json`
- `e2e/support/global-setup.ts`
- `e2e/support/flow.ts`
- `e2e/hardening.spec.ts`
- `e2e/viewer3d.spec.ts`
- `scripts/e2e.ps1`
- `scripts/e2e-preflight.mjs`
- `scripts/e2e-db-reset.sql`
- `scripts/m1-test-projects-report.sql`
- `scripts/m1_rename_examples.py`
- `scripts/m1_inventory.py`
- `scripts/m1_mark_test_projects.py`
- `tests/integration/test_plans_api.py`

Datos y documentación:

- `data/examples/apartment_8_rooms_reference.json`, `data/examples/casa_moderna_3_dormitorios.json`
- `apps/web/public/data/apartment_8_rooms_reference.json`, `apps/web/public/data/casa_moderna_3_dormitorios.json`
- `scripts/seed_example_project.py`
- `README.md`
- `docs/M1-AUDIT.md`
- `docs/MODERN-HOME.md`
- `docs/evidence/m1-inventory/` (proyectos, planos huérfanos y resumen)
- `docs/evidence/m1-backup/manifest.json`, `clean-manifest.json` y `README.md`
- `docs/evidence/m1-cleanup/report.json`, `rehearsal-report.json` y `README.md`
- `scripts/m1_cleanup.py`
- `data/examples/README.md` (corrección de codificación CP1252 → UTF-8 detectada por Ruff; sin cambios de contenido)

## 14. Incidencias pendientes y límites

- **Datos históricos de desarrollo**: los 445 proyectos de prueba y los 4 planos huérfanos se eliminaron tras autorización, inventario y backup. La base queda con 1 proyecto legítimo, 2 planos y 4 versiones (tras el seed v2). El backup conserva el estado anterior.
- **Planos huérfanos**: eliminados tras confirmar que carecían de proyecto y que sus nombres/fechas/hashes correspondían a importaciones de ejemplo. La FK `fk_plans_project_id_projects` se reconstruyó y validó en la base de desarrollo.
- **Vanos salón-cocina**: se mantienen como `door` sin `swing`; visualmente son pasos abiertos, pero el dato no usa `passage`. Alinearlo con el validador P2 es una tarea de dominio posterior.
- **Avisos**: los toasts pueden solaparse transitoriamente con el plano; no con los controles.
- **Integración**: requiere `LOCOLOCO_TEST_DATABASE_URL` y una base terminada en `_test`; en esta auditoría se creó `locoloco_test` local.
- **3D**: la cámara se recrea al entrar de nuevo en 3D; es el comportamiento existente.
- **Publicación**: commit de cierre de M1 en `main` tras las validaciones finales.

## 15. Cierre M1 — nomenclatura y selectores

- El proyecto legítimo pasa a `Viviendas de ejemplo`. Los planos pasan a `Vivienda clásica` y `Vivienda moderna`; los IDs, la geometría, el mobiliario, las versiones y el historial no cambian.
- `scripts/m1_rename_examples.py` actualiza únicamente `projects.name` y `plans.name` del proyecto de ejemplo, con transacción y verificación. No borra registros.
- Los JSON canónicos y sus copias web usan los nuevos nombres; `scripts/seed_example_project.py` crea el proyecto con el nombre nuevo.
- El selector de proyecto filtra por el flag explícito `projects.is_test`; la UI ya no usa patrones de nombre. Los IDs de prueba confirmados se marcan desde `docs/evidence/m1-inventory/projects.csv` con `scripts/m1_mark_test_projects.py`. Los proyectos legítimos de usuario no se renombran ni se ocultan.
- Si no hay selección previa válida, se carga `Viviendas de ejemplo` y su plano clásico. Si la selección anterior sigue existiendo y es visible, se conserva.
- El título del plano en el lienzo usa el nombre presentado del plan seleccionado, de modo que no aparece el nombre técnico antiguo.
- Presentación: los dos desplegables mantienen la cabecera actual, con etiqueta interna, chevron, hover/focus, tooltip de nombre completo y truncado accesible en móvil.
- Capturas: `docs/evidence/m1-header/nomenclature-1920.jpg`, `nomenclature-1440.jpg`, `nomenclature-1440-modern.jpg`, `nomenclature-768.jpg`, `nomenclature-390.jpg`.
- Validación: **138 tests Angular**, **17 E2E**, **0 violaciones axe**, **107 tests Python + 25 integración**, Ruff/mypy/lint/typecheck/build OK. Publicado en el commit de cierre de M1.

## 16. Cierre técnico M1 — backup, procedencia y geometría

### Backup verificado

- Dump local: `backups/spacemind_dev_20261126T150157Z.dump` (ignorado por Git).
- SHA-256: `b9ab6fe6c99f52ef63698806b45cb43edcb45ce8829720abe63bc1995f3f8ac9`; 1.321.963 bytes.
- Manifiesto e instrucciones: `docs/evidence/m1-backup/manifest.json` y `docs/evidence/m1-backup/README.md`.
- `pg_restore --list` correcto y restauración en base temporal con conteos idénticos: 446 proyectos, 506 planos, 631 versiones, 4.810 habitaciones, 5.524 muros, 6.891 huecos, 18.022 muebles, 109 redistribuciones, 172 alternativas y 109 jobs.
- La restauración conserva los **4 planos huérfanos**. Como el origen ya incumple la FK `fk_plans_project_id_projects`, esa FK se añadió `NOT VALID` únicamente en la base temporal de verificación. El dump no se alteró y no se borró ningún registro.
- La base temporal de verificación se eliminó después de comprobar los conteos.

### Inventario definitivo

- `docs/evidence/m1-inventory/projects.csv`: 446 filas con ID, nombre, clasificación, flag propuesto, motivo, fecha, planos y versiones.
- `docs/evidence/m1-inventory/orphan-plans.csv`: 4 planos huérfanos con su `project_id` inexistente.
- `docs/evidence/m1-inventory/summary.json` y `summary.md`: 445 proyectos de prueba, 1 legítimo y 4 planos huérfanos.
- Checksums de ambos CSV en el manifiesto del backup.

### Procedencia explícita

- Migración `e6f7a8b9c0d1_m1_project_provenance.py`: añade `projects.is_test` (false por defecto).
- `scripts/m1_inventory.py` genera el inventario histórico; `scripts/m1_mark_test_projects.py` marca los 445 IDs confirmados. La UI filtra por `isTest`; ya no hay filtros por nombre.
- Un proyecto con nombre potencialmente técnico pero `isTest=false` sigue visible; hay una prueba unitaria que lo cubre.

### Montante central salón-cocina

- Los dos vanos de `wall_kitchen_living` siguen siendo dos `door` sin `swing` con sus dos zonas lógicas.
- `plan-3d-scene.service.ts` detecta vanos contiguos y omite las jambas compartidas; solo conserva las jambas exteriores. La prueba unitaria comprueba que `opening-jamb-end` del primer vano y `opening-jamb-start` del segundo no existen.
- En 2D ambos vanos usan el estilo de paso sin trazo, por lo que la frontera es continua.
- Capturas: `docs/evidence/m1-audit/after-modern-2d-passage.jpg`, `after-modern-3d-mullion.jpg` y `after-modern-3d-mobile.jpg`.

### Habitaciones irregulares

- `furnitureInsideRoom` valida las cuatro esquinas del rectángulo contra el polígono, detecta vértices del polígono dentro del mueble y cruces de aristas; ya no usa solo el bounding box.
- `clampCenter` mantiene el último centro válido si el destino cae en un hueco o zona cóncava.
- Pruebas: movimiento bloqueado hacia el hueco de una habitación en L y detección de un mueble que cruza la muesca de una habitación en U aunque sus cuatro esquinas estén dentro.

### Validación final

- **138 tests Angular**, **17 E2E**, **0 violaciones axe** en escritorio y móvil, **107 tests Python + 25 integración**, Ruff/mypy/lint/Prettier/typecheck/build OK.
- Cabecera sin cambios: 73 px escritorio, 121 px tablet, 158 px móvil.
- La publicación se realizó en el commit de cierre de M1.

## 17. Limpieza definitiva autorizada

### Seguridad previa

- Base confirmada: `spacemind` en `127.0.0.1:5433`; el script rechaza cualquier otra base, puerto o el stack E2E.
- Backup pre-limpieza y manifiesto verificados: SHA-256 `b9ab6fe6…`; inventario y checksums correctos.
- Backup de la base limpia: `backups/spacemind_dev_clean_20261126T155707Z.dump`, SHA-256 `a609d625…`, restauración verificada con 1 proyecto, 2 planos, 4 versiones y 0 planos huérfanos (`clean-manifest.json`).
- Proyecto protegido `Viviendas de ejemplo` (`01a1e8ef-a12d-7354-bc2f-03b7732ae338`) con sus 2 planos, 2 versiones y hashes `6901f224…` / `93c143a2…` verificados antes y después.
- Ensayo previo completo sobre `spacemind_m1_rehearsal` restaurada desde el backup; la producción se ejecutó después, con API y worker detenidos.

### Planos huérfanos

Los 4 planos no tenían proyecto, usaban los nombres antiguos de las dos viviendas, se crearon a las 09:47 y 09:55 (antes del seed legítimo de las 09:56) y sus versiones tenían hashes de los fixtures de ejemplo (`73e097d5…`, `6901f224…`, `93c143a2…`). Se confirmaron como restos de importaciones/seed de pruebas y se eliminaron.

### Conteos

| Tabla               |  Antes | Después | Eliminados |
| ------------------- | -----: | ------: | ---------: |
| projects            |    446 |       1 |        445 |
| plans               |    506 |       2 |        504 |
| plan_versions       |    631 |       2 |        629 |
| rooms               |  4.810 |      14 |      4.796 |
| walls               |  5.524 |      20 |      5.504 |
| openings            |  6.891 |      33 |      6.858 |
| furniture_instances | 18.022 |      62 |     17.960 |
| redistributions     |    109 |       0 |        109 |
| alternatives        |    172 |       0 |        172 |
| jobs                |    109 |       0 |        109 |
| alternative_moves   |  1.331 |       0 |      1.331 |
| furniture_catalog   |     26 |      26 |          0 |

### Transacción e integridad

- Se bloquearon las tablas implicadas y se deshabilitaron **solo los triggers USER** de inmutabilidad durante la transacción; se reahabilitaron antes del commit.
- No se deshabilitaron las FK ni se hizo reset de PostgreSQL.
- Se eliminaron primero movimientos, alternativas, jobs y redistribuciones; después mobiliario, huecos, muros, habitaciones, versiones, planos y proyectos.
- Se reconstruyó `fk_plans_project_id_projects` y se validó; todas las FKs quedaron `convalidated=true`, con 0 violaciones en las comprobaciones de integridad.
- Los 5 triggers de inmutabilidad quedaron habilitados (`tgenabled='O'`).
- Cualquier fallo de precheck, borrado o postcheck habría hecho rollback. El ensayo y la producción terminaron con commit solo tras pasar todas las comprobaciones.

### Seed y residuos

- El seed se ejecutó dos veces: la primera actualizó las dos viviendas a v2 (4 versiones en total) y la segunda no creó nada nuevo. No duplica proyectos ni planos.
- Playwright E2E se ejecutó solo contra el stack aislado; la base de desarrollo permaneció con **1 proyecto / 2 planos / 4 versiones** antes y después.
- Ambas viviendas se verificaron en 2D y 3D; guardado, historial, optimización y cambio de plano quedan cubiertos por los 17 E2E.
- Informe completo: `docs/evidence/m1-cleanup/report.json`; ensayo: `rehearsal-report.json`; resumen: `README.md`.

### Incidencias

- Durante el ensayo, el informe falló al serializar un `datetime` después del commit; se corrigió la serialización y se repitió el ensayo completo desde el backup. La producción no tuvo incidencias.
- El backup pre-limpieza conserva los 4 planos huérfanos; su restauración requiere la excepción de FK documentada. La base de desarrollo ya está limpia.
- No hay backups, `.env`, dumps ni secretos en Git: `backups/` está ignorado y el commit de cierre de M1 solo incluye código, documentación y evidencias verificadas.
