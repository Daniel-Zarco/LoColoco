# Fase 3D-1 — Visor tridimensional

| Campo   | Valor                                           |
| ------- | ----------------------------------------------- |
| Fecha   | 2026-11-04                                      |
| Estado  | Completada y validada localmente                |
| Alcance | Visor 3D de solo lectura integrado en el editor |
| Stack   | Angular 21, Three.js 0.180, OrbitControls       |
| Backend | Sin cambios                                     |
| Git     | Publicado en `main`                             |

## 1. Resultado

El editor incorpora un selector **2D / 3D** visible en la barra superior. La vista 2D sigue siendo la inicial y conserva todas sus funciones. Al activar 3D se carga de forma perezosa un visor ortográfico con la vivienda completa, suelos por habitación, muros con huecos, puertas/ventanas y volúmenes de mobiliario construidos directamente desde el snapshot canónico.

El visor permite rotar, hacer zoom, desplazar, cambiar entre isométrica y cenital, restablecer la cámara y volver a 2D. Si WebGL no está disponible, muestra un fallback con un botón de retorno a 2D.

## 2. Contrato canónico analizado

El contrato `PlanDocument` usa:

- `units: 'mm'`.
- Origen superior izquierdo, eje X a la derecha, eje Y hacia abajo.
- Rotación de mobiliario en sentido horario.
- Habitaciones mediante `polygonMm`.
- Muros mediante `startMm`, `endMm`, `thicknessMm`, `heightMm` y `openings`.
- Aperturas con `kind` (`door`, `window`, `passage`), `offsetMm`, `widthMm`, `heightMm` y `sillMm` opcional.
- Mobiliario con `centerMm`, `widthMm`, `depthMm`, `rotationDeg`, `heightMm` y `roomId`.

El visor no muta ni reconstruye el modelo: recibe el `PlanDocument` actual del store.

## 3. Transformación de unidades y ejes

La conversión central está en `plan-3d-geometry.ts`:

| Canon 2D                   | Three.js    | Fórmula                              |
| -------------------------- | ----------- | ------------------------------------ |
| X del plano                | X del mundo | `x = xMm / 1000`                     |
| Y del plano                | Z del mundo | `z = yMm / 1000`                     |
| Elevación                  | Y del mundo | `y = elevationMm / 1000`             |
| Rotación horaria del plano | Rotación Y  | `rotationY = -rotationDeg * π / 180` |

Three.js usa Y como eje vertical. El plano 2D se apoya en el plano XZ del mundo. La vista cenital usa `camera.up = (0, 0, -1)` para conservar la orientación visual del plano.

Las habitaciones se construyen con `ShapeGeometry` usando `(x, -y)` y rotación `-π/2` sobre X, lo que devuelve la geometría al plano XZ con normales hacia arriba.

## 4. Integración Angular

### Archivos

| Archivo                                                    | Función                                                          |
| ---------------------------------------------------------- | ---------------------------------------------------------------- |
| `features/plan-3d/plan-3d.component.{ts,html,css}`         | Ciclo de vida del renderer, cámara, controles, resize y fallback |
| `features/plan-3d/plan-3d-scene.service.ts`                | Construcción y liberación de la escena Three.js                  |
| `features/plan-3d/plan-3d-geometry.ts`                     | Transformación de ejes, muros y huecos sin depender del DOM      |
| `features/plan-editor/plan-editor.component.{ts,html,css}` | Selector 2D / 3D y montaje diferido                              |
| `e2e/viewer3d.spec.ts`                                     | Correspondencia, cámara, resize, fallback y ciclo de vida        |

### Carga diferida

El visor se monta dentro de `@if (viewMode() === '3d')` con `@defer (on immediate)`. El build separa Three.js y el visor en un chunk `plan-3d-component`; la vista 2D no descarga ese chunk hasta que el usuario pulsa 3D.

## 5. Construcción de la escena

### Suelos

Cada habitación genera una `ShapeGeometry` desde su polígono canónico. El material usa la paleta pastel existente por tipo de estancia. Los suelos reciben sombra.

### Muros

Cada muro se divide en cajas a lo largo de su eje:

1. Segmento sólido antes de cada hueco.
2. Dintel sobre el hueco.
3. Alféizar bajo ventanas cuando `sillMm` está disponible.
4. Segmento sólido después del último hueco.

El grosor visual usa `thicknessMm` y la altura usa `heightMm`. No se usa CSG ni se modifica la geometría canónica.

### Puertas, ventanas y pasos

- **Puerta:** hueco con plano cálido semitransparente de ancho y alto dados.
- **Ventana:** hueco con plano azul translúcido; si existe `sillMm`, se respeta.
- **Paso:** hueco sin plano.
- La hoja, el marco, el giro y el lado de apertura no se modelan en 3D-1.

### Mobiliario

Cada pieza se representa como una caja de `widthMm × heightMm × depthMm`, centrada en `centerMm` y rotada según `rotationDeg`. Se añaden aristas sutiles, sombras y colores por categoría. Los modelos realistas quedan para 3D-2.

### Iluminación y materiales

- Luz hemisférica cálida.
- Luz ambiental suave.
- Luz direccional con sombras PCF suaves.
- `ACESFilmicToneMapping` y espacio de color sRGB.
- Materiales `MeshStandardMaterial` con la paleta actual.

## 6. Cámara y controles

- Cámara `OrthographicCamera`.
- Vista isométrica inicial con dirección normalizada `(1, 1, 1)`.
- Vista cenital con dirección `(0, 1, 0)` y `up = (0, 0, -1)`.
- `OrbitControls` para rotación, zoom, paneo, damping y teclado.
- Ajuste automático por proyección de las ocho esquinas del `Box3` del modelo en espacio de cámara.
- Botones **Isométrica**, **Cenital** y **Restablecer**.
- `ResizeObserver` sobre el host y actualización del frustum al cambiar tamaño.

## 7. Ciclo de vida y limpieza

- `Dispose` de geometrías y materiales al reconstruir o destruir.
- `controls.dispose()` y eliminación del listener de pérdida de contexto.
- `renderer.dispose()` y `forceContextLoss()`.
- Cancelación del `requestAnimationFrame`.
- Desconexión del `ResizeObserver`.
- El cambio 3D → 2D desmonta el componente y libera el canvas.
- El ciclo 2D → 3D → 2D se repite en E2E para comprobar que no hay fugas visibles.

## 8. Accesibilidad y fallback

- Selector 2D / 3D con `aria-pressed`.
- Canvas con `role="application"`, foco y descripción de controles.
- Botones de cámara etiquetados.
- Fallback con mensaje y botón **Volver a 2D** si WebGL falla.
- Si el contexto WebGL se pierde, se detiene el render y se muestra el fallback.
- Axe WCAG A/AA: **0 violaciones** en la vista 3D.

## 9. Validación

| Comprobación                 | Resultado                                                                                                   |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------- |
| Angular unitarias            | **94 tests passed**                                                                                         |
| Cobertura global             | **78,96 % statements**, **78,41 % líneas**, **69,66 % ramas**                                               |
| Cobertura geometría 3D       | **92,85 % statements**                                                                                      |
| Cobertura servicio de escena | **93,85 % statements**                                                                                      |
| E2E Playwright               | **12 passed** en **27,1 s**                                                                                 |
| Axe WCAG A/AA                | 0 violaciones                                                                                               |
| ESLint                       | OK                                                                                                          |
| Prettier                     | OK                                                                                                          |
| TypeScript app / E2E         | OK                                                                                                          |
| Build Angular                | OK                                                                                                          |
| Docker                       | Web reconstruida y healthy en `http://localhost:8080`                                                       |
| `npm audit --omit=dev`       | 0 vulnerabilidades de producción                                                                            |
| `npm audit` completo         | 26 moderadas en tooling de desarrollo (`glob`/`minimatch` en Angular CLI/ESLint), sin impacto en producción |

La cobertura global baja respecto a la UI 2D porque el renderer WebGL no es ejecutable en jsdom; su comportamiento se cubre con E2E en Chrome real.

## 10. Métricas básicas

Medición local en Chrome headless sobre la vivienda de referencia de 8 estancias:

| Métrica                          |  Valor |
| -------------------------------- | -----: |
| Habitaciones                     |      8 |
| Muros                            |      8 |
| Cajas de muro                    |     24 |
| Aperturas                        |      8 |
| Volúmenes de mobiliario          |     28 |
| Meshes del modelo                |     68 |
| Tiempo de construcción de escena | 5,4 ms |
| Draw calls (incluye sombras)     |    104 |
| Triángulos                       |    672 |

Bundle:

| Elemento                       |       Raw | Transferencia |
| ------------------------------ | --------: | ------------: |
| Main                           | 194,08 kB |      42,88 kB |
| Chunk inicial compartido       | 139,48 kB |      41,62 kB |
| Total inicial                  | 336,25 kB |      85,55 kB |
| Chunk lazy `plan-3d-component` | 553,61 kB |     117,41 kB |

## 11. Limitaciones del contrato

- No hay mallas realistas de mobiliario; 3D-1 usa volúmenes.
- Los muros se resuelven con cajas, sin booleanas CSG ni uniones en inglete.
- Las puertas y ventanas son planos sin grosor; no se modelan hojas, marcos, manillas ni giro.
- Si `sillMm` falta en una ventana, el hueco se representa desde el suelo. No se inventa un alféizar.
- No se modelan techos.
- La representación de aperturas no altera el contrato ni la validación 2D.
- No se implementa edición 3D, importación ni IA.
- No se modifican backend, contratos ni optimizador.

## 12. Evidencias

Las capturas específicas de 3D-1 quedaron superadas por la representación de 3D-2. La evidencia vigente está en [`docs/evidence/3d-phase2/`](evidence/3d-phase2/), incluida la alternativa 2D cuando WebGL no está disponible:

- [`3d2-desktop-fallback.jpg`](evidence/3d-phase2/3d2-desktop-fallback.jpg)

## 13. Conclusión

3D-1 entrega un visor fiable, ligero y desacoplado del modelo canónico. La vista 2D sigue siendo la fuente de edición y el fallback universal, mientras el visor aporta una lectura espacial inmediata de la vivienda sin introducir cambios en backend ni en la lógica del optimizador.
