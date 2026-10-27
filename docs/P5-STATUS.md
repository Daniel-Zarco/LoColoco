# Estado de P5 — Editor visual SVG

| Campo | Valor |
|---|---|
| Fecha | 2026-10-27 |
| Estado | Editor visual completado; integración UI-API y flujo de generación/comparación pendientes para P6 |
| Alcance | Angular 21, SVG, edición local de mobiliario, undo/redo, zoom y pan |
| P6 | No iniciado; integración UI-API y flujo completo pendientes |

## 1. Alcance implementado

- Interfaz responsive que sustituye la portada P0.
- Carga del fixture `data/examples/apartment_8_rooms_reference.json` mediante un asset estático.
- SVG con capas separadas para habitaciones, muros, huecos y mobiliario.
- Renderizado en milímetros con `viewBox`, proporciones reales y etiquetas contextuales.
- Puertas, ventanas y pasos de apertura; el fixture de referencia solo contiene puertas, pero la capa de ventanas está cubierta por tests.
- Selección de muebles y habitaciones desde SVG con ratón, teclado o toque.
- Selección de una o dos habitaciones; la tercera se rechaza con aviso explícito.
- Arrastre de muebles con ajuste configurable de 50 mm y límites del plano.
- Rotación en pasos de 0/90/180/270 grados.
- Bloqueo y desbloqueo de mobiliario.
- Edición de ancho, profundidad y altura con límites y validación local.
- Ajuste fino mediante cruceta táctil y flechas del teclado.
- Deshacer/rehacer acotado a la sesión, con acciones etiquetadas.
- Zoom con botones, rueda y gesto de pellizco; desplazamiento con herramienta de mano y arrastre táctil.
- Ajuste a pantalla y rejilla visual de 500 mm.
- Capas activables: muros, huecos, mobiliario, rejilla y ajuste.
- Indicadores visibles de borrador local, cambios sin guardar y validación definitiva en servidor.
- Panel de propiedades con posición, medidas y avisos geométricos explícitamente orientativos.
- Estados de carga, error, vacío y avisos mediante `aria-live`.
- Estado de edición separado del JSON original: el plano cargado se clona y nunca se muta.
- Sin alta, baja ni edición de muros, habitaciones o huecos.

## 2. Frontera P5

Este corte implementa el **editor visual y el visor**. No incluye:

- Guardado de la edición como versión hija desde la UI.
- Creación de jobs de redistribución desde la UI, polling, cancelación y progreso.
- Comparación de alternativas, diff de movimientos y aceptación.
- Importación de JSON desde archivo en la UI.
- i18n con claves externas.
- Pruebas e2e en navegador real.

Esas piezas dependen de la integración UI-API prevista para P6 y no se adelantaron en este corte.

## 3. Criterios cubiertos

| Criterio | Estado |
|---|---|
| AC-02 selección de 1–2 habitaciones y rechazo de la tercera | Cubierto y probado |
| AC-16 navegación por teclado y etiquetas ARIA básicas | Cubierto; contraste revisado visualmente, sin auditoría externa |
| AC-18 seleccionar/mover/rotar/bloquear/medir/undo-redo | Cubierto; guardado de versión queda pendiente de integración |
| AC-19 rotaciones de 90° y estructura de solo lectura | Cubierto por modelo, UI y store |
| AC-21 reutilización del validador | La UI no persiste; la validación autoritativa sigue en API/P2 |

## 4. Validaciones ejecutadas

| Comprobación | Resultado |
|---|---|
| `npm run web:test` | **33 tests passed** |
| Cobertura Angular | 83,66 % statements, 82,66 % líneas, 71,72 % ramas |
| `npm run lint:js` | OK |
| `npm run format:js:check` | OK |
| `npm run typecheck:js` | OK |
| `npm run web:build` | OK; sin warnings de presupuesto |
| Estados local/sin guardar y avisos orientativos | Cubiertos por tests de UI |
| Gestos de pan y pinch | Cubiertos por tests de canvas |
| Fixture público vs. canónico | Verificado por test automático de igualdad JSON |
| Escritorio y móvil | Chrome headless a 1440×1000 y 390×844; sin overflow horizontal |
| Docker `web` | Build y healthcheck OK |
| Web `http://127.0.0.1:8080/` | 200 |
| Asset del fixture | 200; 13 877 bytes |
| Proxy `/api/health` | 200 |
| Ruff / formato / mypy Python | OK |
| Contratos | OK |
| Pytest backend y contratos | **112 passed**, 91 % cobertura |

## 5. Limitaciones no bloqueantes

- El fixture de referencia no contiene ventanas; el renderizado de ventanas se verifica con un fixture de test con huecos de ventana.
- Los avisos de fuera de habitación y solape son previsualizaciones AABB para rotaciones de 90°; el servidor sigue siendo la autoridad geométrica.
- La edición no se persiste todavía; al recargar se vuelve al fixture original.
- No se implementó i18n externa ni e2e con navegador real.
- No se añadieron librerías de UI. `@vitest/coverage-v8` se añadió solo como herramienta de test.
- No se modificó ningún endpoint, migración, worker ni contrato P0–P4.

## 6. Estado

El editor visual P5 queda funcional y probado para el alcance solicitado. La integración UI-API de generación, comparación, guardado y aceptación queda pendiente para P6 y no forma parte de este corte.
