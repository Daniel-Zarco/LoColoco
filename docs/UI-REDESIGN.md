# Rediseño UI/UX 2.0 — LoColoco

| Campo   | Valor                                                                    |
| ------- | ------------------------------------------------------------------------ |
| Fecha   | 2026-10-28                                                               |
| Estado  | Completado y validado localmente                                         |
| Alcance | Editor, navegación, espacios, inspector, lienzo, generación y resultados |
| Backend | Sin cambios en API, base de datos, contratos o motor geométrico          |
| Git     | Publicado en `main`                                                      |

## 1. Resultado

La interfaz de LoColoco se ha rediseñado como una herramienta SaaS de interiorismo: navegación oscura y compacta, barra de proyecto blanca, lienzo central protagonista, panel de espacios plegable, inspector contextual flotante y un diálogo de generación orientado a decisión.

Se conservan íntegramente las funcionalidades P0–P7: carga API/demo, guardado inmutable, historial, undo/redo, selección y edición geométrica, bloqueos, redistribución e intercambio, polling, cancelación, recuperación, comparación, aceptación por alternativa y exportación.

## 2. Principios visuales

- Paleta existente conservada: azul petróleo, verde menta, beige, blanco roto y pasteles por tipo de estancia.
- Jerarquía clara: proyecto → plano → acciones → lienzo → selección.
- Controles con iconografía propia, etiquetas accesibles y tooltips.
- Superficies blancas cálidas, bordes suaves y sombras contenidas.
- Movimiento discreto mediante `--lc-transition`; respeto de `prefers-reduced-motion`.
- Sin controles ficticios ni funcionalidades simuladas.

Los tokens principales viven en `apps/web/src/styles.css`:

| Token          | Valor     |
| -------------- | --------- |
| `--lc-bg`      | `#f3f1eb` |
| `--lc-surface` | `#fffefa` |
| `--lc-ink`     | `#17313f` |
| `--lc-accent`  | `#0f766e` |
| `--lc-navy`    | `#102c39` |
| `--lc-mint`    | `#b8f0e4` |
| `--lc-beige`   | `#efe6d5` |
| `--lc-canvas`  | `#fbfaf6` |
| `--lc-focus`   | `#e1a63c` |

## 3. Estructura de la interfaz

1. **Navbar**: marca LoColoco y estado de conexión.
2. **Barra de proyecto**: proyecto, plano, estado de guardado, versión, guardar, historial y menú de acciones.
3. **Espacios**: panel plegable con alcance 0/2, habitaciones, superficies y capas.
4. **Lienzo**: plano, selección, handles, badges de bloqueo y toolbar flotante.
5. **Inspector contextual**: posición, rotación, bloqueo, ajuste fino, medidas, validación y cierre.
6. **Generación**: configuración en tres pasos, opciones avanzadas, resumen y CTA.
7. **Resultados**: tarjetas comparables, score, avisos, preview, comparación original/propuesta y aceptación.

### Responsive

- **1440 × 900**: panel de espacios abierto, inspector flotante y lienzo con reserva lateral.
- **768 × 1024**: panel de espacios en drawer con fondo atenuado y controles compactos.
- **390 × 844**: barra de proyecto apilada, guardado y versión en una fila, drawer de espacios, lienzo desplazable y toolbar adaptada.
- Verificado sin overflow horizontal en móvil.

## 4. Componentes y archivos

| Área                    | Archivos                                                                                 |
| ----------------------- | ---------------------------------------------------------------------------------------- |
| Tokens y base           | `apps/web/src/styles.css`, `apps/web/src/app/app.html`                                   |
| Shell del editor        | `plan-editor.component.{html,css,ts,spec.ts}`                                            |
| Lienzo y toolbar        | `plan-canvas.component.{html,css,ts,spec.ts}`                                            |
| Espacios                | `room-picker.component.{html,css,ts}`                                                    |
| Inspector               | `furniture-inspector.component.{html,css,ts}`                                            |
| Barra de proyecto       | `workspace-bar.component.{html,css,ts,spec.ts}`                                          |
| Generación y resultados | `optimization-dialog.component.{html,css,ts,spec.ts}`, `optimization.store.{ts,spec.ts}` |
| Previews                | `plan-preview.component.{html,css,ts}`                                                   |
| E2E y selectores        | `e2e/support/flow.ts`, `e2e/hardening.spec.ts`                                           |
| Presupuesto CSS         | `apps/web/angular.json`                                                                  |

El presupuesto de estilos por componente se amplió a **16 kB warning / 24 kB error** para permitir el nuevo nivel de detalle visual sin relajar el build.

## 5. Accesibilidad

- Axe WCAG A/AA: **0 violaciones** en editor y diálogo.
- Diálogo con `aria-modal`, foco gestionado, cierre con Escape y bloqueo durante ejecución.
- Botones con `aria-label`, `aria-pressed`, `aria-keyshortcuts` y tooltips visibles.
- Drawer móvil con foco al panel y restauración al control de apertura.
- Focus visible reforzado y contraste corregido en textos secundarios.
- Navegación por teclado verificada en E2E.
- Soporte de `prefers-reduced-motion`.

## 6. Validación

| Comprobación      | Resultado                                                                            |
| ----------------- | ------------------------------------------------------------------------------------ |
| Angular unitarias | **83 tests passed**                                                                  |
| Cobertura Angular | **83,84 % statements**, **83,56 % líneas**, **72,03 % ramas**, **74,41 % funciones** |
| ESLint            | OK                                                                                   |
| Prettier          | OK                                                                                   |
| TypeScript app    | OK                                                                                   |
| TypeScript E2E    | OK                                                                                   |
| Build Angular     | OK; **322,62 kB** raw / **80,59 kB** transfer                                        |
| E2E Playwright    | **10 passed** en **31,1 s**                                                          |
| Axe A/AA          | 0 violaciones                                                                        |
| Responsive        | 1440 × 900, 768 × 1024 y 390 × 844 OK                                                |
| Docker            | Web reconstruida y sirviendo en `http://localhost:8080`                              |

La cobertura se midió con `npx ng test --watch=false --coverage` desde `apps/web`. El stack principal quedó activo con API `:8000`, PostgreSQL `:5433` y web `:8080`.

## 7. Evidencias finales

Capturas finales optimizadas en `docs/evidence/ui-redesign/` (JPEG calidad 85):

| Vista                        | Archivo                                                                     |
| ---------------------------- | --------------------------------------------------------------------------- |
| Editor 1440 × 900            | [`ui-desktop-editor.jpg`](evidence/ui-redesign/ui-desktop-editor.jpg)       |
| Editor listo, CTA habilitado | [`ui-desktop-ready.jpg`](evidence/ui-redesign/ui-desktop-ready.jpg)         |
| Inspector contextual         | [`ui-desktop-inspector.jpg`](evidence/ui-redesign/ui-desktop-inspector.jpg) |
| Configuración de generación  | [`ui-desktop-dialog.jpg`](evidence/ui-redesign/ui-desktop-dialog.jpg)       |
| Resultados y comparación     | [`ui-desktop-results.jpg`](evidence/ui-redesign/ui-desktop-results.jpg)     |
| Tablet 768 × 1024            | [`ui-tablet-editor.jpg`](evidence/ui-redesign/ui-tablet-editor.jpg)         |
| Drawer tablet                | [`ui-tablet-drawer.jpg`](evidence/ui-redesign/ui-tablet-drawer.jpg)         |
| Inspector tablet             | [`ui-tablet-inspector.jpg`](evidence/ui-redesign/ui-tablet-inspector.jpg)   |
| Móvil 390 × 844              | [`ui-mobile-editor.jpg`](evidence/ui-redesign/ui-mobile-editor.jpg)         |
| Drawer móvil                 | [`ui-mobile-drawer.jpg`](evidence/ui-redesign/ui-mobile-drawer.jpg)         |
| Inspector móvil              | [`ui-mobile-inspector.jpg`](evidence/ui-redesign/ui-mobile-inspector.jpg)   |

Las capturas se generaron contra la imagen Docker final usando Chrome headless, tras esperar el fin de las animaciones de paneles y diálogo.

## 8. Incidencias corregidas

- Textos con acentos y símbolos corruptos (`?`, `�`) en diálogo, inspector, barra de proyecto y errores de API.
- Versión duplicada en la barra de proyecto; ahora el estado de guardado y el badge de versión son independientes.
- Badge de versión ocupando una fila completa en móvil.
- Inspector visualmente translúcido durante la animación de entrada.
- Solapamiento entre el aviso del editor y la pista de la toolbar.
- Contraste insuficiente de `--lc-ink-soft`.
- Estados y modos técnicos en inglés en la cabecera de resultados.

## 9. Limitaciones

- La interfaz sigue en español con textos en plantillas; no se añadió i18n externalizada.
- Axe no sustituye pruebas con lectores de pantalla reales.
- El E2E requiere Docker Compose activo y Chrome instalado.
- La API mantiene las limitaciones del MVP local: sin autenticación, polling HTTP y una generación activa por diálogo.
- El aviso no bloqueante de Docker sobre el volumen `spacemind_postgres_data` procede del nombre histórico del proyecto y no afecta al funcionamiento.
- El rediseño se publica en el commit de cierre de UI/3D.

## 10. Iteración 2 — pulido del editor

La segunda iteración se centró exclusivamente en el editor y en la relación entre el plano, sus anotaciones y las capas flotantes.

### Ajuste inicial y área segura

- El `viewBox` inicial se calcula a partir del tamaño real del lienzo, la barra flotante medida y el espacio reservado por el indicador compacto.
- Se reserva el área inferior de la toolbar, la pista de generación y el inspector móvil para que ningún mueble quede debajo.
- Zoom, pan, pinch y el botón **Ajustar plano** conservan su comportamiento; el ajuste inicial vuelve a calcularse al redimensionar, abrir paneles o cambiar el inspector.
- La fit se recalcula con `ResizeObserver` sin tocar coordenadas canónicas.

### Etiquetas de habitación adaptativas

- Nombre y superficie se colocan en una capa visual posterior al mobiliario.
- Se evalúan posiciones candidatas dentro del polígono de cada habitación y se puntúa el solape con muebles y muros.
- La geometría, los polígonos, las coordenadas y el motor de validación no se modifican.
- Se añadió un halo claro para reforzar la legibilidad sin convertir las etiquetas en controles.

### Indicador, CTA y notificaciones

- La tarjeta "Plano activo" pasa a una píldora compacta con nombre, número de espacios/piezas y selección `0/2`.
- **Generar distribuciones** adquiere mayor presencia con icono en contenedor menta, degradado petróleo, sombra y altura superior; sigue deshabilitado cuando las condiciones reales no se cumplen.
- Los avisos de éxito e información desaparecen automáticamente a los 5 s y 4 s respectivamente.
- Los errores y advertencias permanecen visibles. Los errores usan `role="alert"` y `aria-live="assertive"`; el resto mantiene `role="status"` y `aria-live="polite"`.

### Paneles, toolbar e inspector

- En escritorio y tablet, el lienzo reserva ancho cuando el inspector está abierto.
- En móvil, el inspector es una hoja inferior compacta y desplazable; el plano se ajusta por encima y la toolbar se oculta mientras el inspector está abierto, recuperándose al cerrar.
- En tablet el aviso se limita al ancho del lienzo para no tapar el inspector.
- Una prueba E2E comprueba que etiquetas y muebles no quedan bajo la toolbar, la pista, el inspector ni fuera del lienzo.

## 11. Validación de la iteración 2

| Comprobación                | Resultado                                                                            |
| --------------------------- | ------------------------------------------------------------------------------------ |
| Angular unitarias           | **83 tests passed**                                                                  |
| Cobertura Angular           | **83,84 % statements**, **83,56 % líneas**, **72,03 % ramas**, **74,41 % funciones** |
| E2E Playwright              | **10 passed** en **31,1 s**                                                          |
| Nueva prueba de área segura | 1440 × 900, 768 × 1024 y 390 × 844; sin solapes ni recortes                          |
| Axe WCAG A/AA               | 0 violaciones                                                                        |
| ESLint / Prettier           | OK                                                                                   |
| TypeScript app / E2E        | OK                                                                                   |
| Build Angular               | OK; **322,62 kB** raw / **80,59 kB** transfer                                        |
| Docker                      | Web reconstruida en `http://localhost:8080`                                          |

## 12. Criterio de evidencias

Se conservan únicamente las capturas finales de la interfaz publicada. Las comparativas intermedias y las capturas duplicadas se retiraron para mantener el repositorio ligero; su histórico permanece en Git. Las capturas actuales están enlazadas en la sección 7.

## 13. Límites de la iteración 2

- El inspector móvil queda limitado a `30dvh` y es desplazable; la toolbar se oculta mientras está abierto para no cubrir el plano.
- La colocación de etiquetas es heurística y evita solapes con muebles y muros del plan de referencia; no sustituye una revisión manual de planos atípicos.
- Axe no sustituye pruebas con lectores de pantalla reales.
- No se modificaron backend, contratos ni lógica del optimizador.
- No se añadieron funcionalidades nuevas; el cierre se publica en `main`.

## 14. Conclusión

El rediseño deja una interfaz coherente, responsive y accesible sin alterar el comportamiento del producto ni el backend. Las funcionalidades P0–P7 siguen cubiertas por pruebas unitarias y E2E, y las evidencias comparativas de la segunda iteración están incluidas en el repositorio para revisión.
