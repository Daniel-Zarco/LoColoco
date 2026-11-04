# Fase 3D-2 — Mobiliario realista y visualización arquitectónica

| Campo   | Valor                                                                        |
| ------- | ---------------------------------------------------------------------------- |
| Fecha   | 2026-11-04                                                                   |
| Estado  | Completada y validada localmente                                             |
| Alcance | Mobiliario, materiales, paredes inteligentes, puertas/ventanas e iluminación |
| Stack   | Angular 21 + Three.js 0.180                                                  |
| Backend | Sin cambios                                                                  |
| Git     | Publicado en `main`                                                          |

## 1. Resultado

El visor 3D deja de ser una maqueta de bloques y pasa a una representación arquitectónica reconocible: suelos de madera o cerámica, paredes blancas cálidas, puertas con marco y hoja, ventanas con cristal y alféizar cuando existen, mobiliario detallado por tipología y un modo de paredes inteligente activo por defecto.

La vista 2D sigue siendo la vista inicial y conserva edición, guardado, versiones, jobs, alternativas e historial. El visor sigue siendo de solo lectura.

## 2. Modelos utilizados y licencias

No se incorporaron GLB/glTF externos en esta fase. Para garantizar funcionamiento offline, ausencia de dependencias en runtime y licencias verificables, se implementó un catálogo procedural detallado con Three.js.

### Licencias

- **Three.js 0.180**: MIT.
- **RoundedBoxGeometry** (`three/addons`): MIT, incluido en Three.js.
- **Modelos, texturas y materiales procedurales**: creados para LoColoco en este repositorio, sin assets externos.
- No se descargan modelos, texturas ni fuentes en tiempo de ejecución.

### Catálogo procedural

| Tipología             | `catalogId`                    | Elementos principales                           |
| --------------------- | ------------------------------ | ----------------------------------------------- |
| Sofá                  | `sofa_3p`                      | Base, cojines, respaldo, brazos                 |
| Sillón                | `armchair`                     | Base, cojín, respaldo, brazos                   |
| Mesa auxiliar         | `coffee_table`                 | Tapa, patas                                     |
| Mesa de comedor       | `dining_table`                 | Tapa, patas                                     |
| Silla                 | `chair`                        | Asiento, respaldo, patas                        |
| Escritorio            | `desk_120`                     | Tapa, patas, cajonera, tiradores                |
| Cama doble/individual | `bed_160`, `bed_135`, `bed_90` | Canapé, colchón, cabecero, almohadas, manta     |
| Mesilla               | `nightstand_45`                | Cuerpo, cajón, tirador                          |
| Armario               | `wardrobe_1p`                  | Cuerpo, puertas, tiradores                      |
| Cómoda                | `dresser_120`                  | Cuerpo, cajones, tiradores                      |
| Estantería            | `shelf`                        | Laterales, trasera, baldas                      |
| Frigorífico           | `fridge`                       | Cuerpo, puertas, tiradores                      |
| Cocina                | `stove`                        | Cuerpo, encimera, fogones, horno, tirador       |
| Encimera              | `counter_120`                  | Mueble bajo, encimera, puertas, tiradores       |
| Fregadero             | `kitchen_sink`                 | Mueble, encimera, cubeta, grifo                 |
| Lavavajillas          | `dishwasher`                   | Cuerpo, frente, tirador                         |
| Inodoro               | `toilet`                       | Base, taza, cisterna, tapa                      |
| Lavabo                | `bathroom_sink`                | Mueble, lavabo, grifo                           |
| Ducha                 | `shower`                       | Plato, paneles de cristal, estructura, rociador |
| Fallback              | Cualquier otro                 | Volumen con tapa y acabado neutro               |

Cada modelo se construye dentro de la huella, la altura y la orientación del mueble canónico. Las pruebas comprueban que ningún modelo supera `widthMm`, `depthMm` ni `heightMm`.

## 3. Materiales arquitectónicos

- **Salón, dormitorios, despacho y comedor:** madera clara con textura procedural sutil.
- **Cocina y baños:** cerámica suave con junta discreta.
- **Distribuidor, almacenaje y otros:** acabado neutro.
- **Paredes:** blanco cálido.
- **Mobiliario:** madera, tela, metal, cerámica, cristal y superficies mates.
- **Muebles bloqueados:** contorno ámbar discreto.

Las texturas se generan con `DataTexture`, sin imágenes externas. Se reutilizan materiales y geometrías mediante cachés por dimensiones y tipo. Los suelos usan `MeshStandardMaterial`; el cristal usa transparencia simple para evitar el coste de una segunda pasada de transmisión.

## 4. Paredes inteligentes

| Modo            | Comportamiento                                                                                    |
| --------------- | ------------------------------------------------------------------------------------------------- |
| **Inteligente** | Atenúa paredes cercanas a la cámara y mantiene visibles las paredes de fondo. Es el modo inicial. |
| **Completo**    | Todas las paredes y huecos visibles.                                                              |
| **Sin paredes** | Solo suelos y mobiliario.                                                                         |

La atenuación se calcula por la proyección del centro de cada muro respecto a la dirección horizontal de la cámara. Se interpola la opacidad para evitar parpadeos al rotar. Cambiar de modo fuerza una actualización única del shadow map. No se altera la geometría, los huecos ni el contrato.

## 5. Puertas y ventanas

- **Puerta:** marco superior y laterales, hoja cerrada y tirador metálico.
- **Ventana:** marco, cristal translúcido, travesaño inferior y alféizar si `sillMm` existe.
- **Paso:** marco sin hoja ni cristal.
- No se modela el giro de la hoja; el contrato conserva `swing`, pero 3D-2 representa la hoja cerrada.
- Si el contrato no aporta `sillMm`, no se inventa el alféizar.
- El grosor de marcos y hojas es una aproximación visual documentada; no modifica medidas canónicas ni validaciones.

## 6. Iluminación y cámara

- Luz hemisférica cálida y ambiental suave.
- Luz direccional equilibrada con sombras PCF suaves.
- `shadow.intensity = 0.62` para evitar sombras excesivamente oscuras.
- Shadow map estático entre rebuilds para reducir draw calls por frame.
- Cámara ortográfica isométrica y cenital.
- Zoom, rotación, paneo, teclado y botón de restablecimiento.
- Encuadre automático por proyección de las esquinas del modelo.

## 7. Rendimiento

Medición local en Chrome headless, sin GPU física dedicada, sobre la vivienda de referencia de 8 estancias:

| Métrica                                   |   Valor |
| ----------------------------------------- | ------: |
| Estancias                                 |       8 |
| Muros                                     |       8 |
| Cajas de muro                             |      24 |
| Aperturas                                 |       8 |
| Muebles                                   |      28 |
| Meshes renderizables                      |     232 |
| Materiales                                |      50 |
| Geometrías                                |     104 |
| Texturas de escena                        |       3 |
| Draw calls estables                       |     236 |
| Triángulos                                |  22 012 |
| Construcción de escena                    |  ~20 ms |
| Carga desde pulsar 3D hasta primer render | ~570 ms |
| FPS desktop headless                      |     ~60 |
| FPS móvil headless                        |     ~60 |
| Memoria GPU de geometrías                 |     104 |
| Memoria GPU de texturas                   |       4 |

Bundle:

| Elemento                       |       Raw | Transferencia |
| ------------------------------ | --------: | ------------: |
| Total inicial                  | 336,25 kB |      85,43 kB |
| Chunk lazy `plan-3d-component` | 573,81 kB |     122,44 kB |

Optimizaciones aplicadas:

- Caché de geometrías por dimensiones.
- Materiales compartidos por tipología.
- Sin transmisión física en cristales.
- Shadow map actualizado solo al reconstruir o cambiar el modo de paredes.
- Carga diferida del visor.
- Limpieza de geometrías, materiales, texturas, renderer, controles y contexto WebGL.

## 8. Validación

| Comprobación                    | Resultado                                                                                                   |
| ------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| Angular unitarias               | **118 tests passed**                                                                                        |
| Cobertura global                | **79,19 % statements**, **78,75 % líneas**, **69,77 % ramas**                                               |
| Cobertura mobiliario procedural | **95,32 % statements**                                                                                      |
| Cobertura servicio de escena    | **96,51 % statements**                                                                                      |
| Playwright E2E                  | **12 passed** en **27,4 s**                                                                                 |
| Axe WCAG A/AA                   | 0 violaciones                                                                                               |
| ESLint / Prettier               | OK                                                                                                          |
| TypeScript app / E2E            | OK                                                                                                          |
| Build Angular                   | OK                                                                                                          |
| Docker                          | Web reconstruida y healthy en `http://localhost:8080`                                                       |
| `npm audit --omit=dev`          | 0 vulnerabilidades de producción                                                                            |
| `npm audit` completo            | 26 moderadas en tooling de desarrollo (`glob`/`minimatch` en Angular CLI/ESLint), sin impacto en producción |

Las pruebas de mobiliario recorren las 20 tipologías y el fallback, comprobando que cada modelo tiene contenido y no excede su huella o altura canónica.

## 9. Evidencias

Capturas finales optimizadas en `docs/evidence/3d-phase2/` (JPEG calidad 85):

- [`3d2-desktop-smart.jpg`](evidence/3d-phase2/3d2-desktop-smart.jpg)
- [`3d2-desktop-full.jpg`](evidence/3d-phase2/3d2-desktop-full.jpg)
- [`3d2-desktop-none.jpg`](evidence/3d-phase2/3d2-desktop-none.jpg)
- [`3d2-desktop-top.jpg`](evidence/3d-phase2/3d2-desktop-top.jpg)
- [`3d2-tablet-smart.jpg`](evidence/3d-phase2/3d2-tablet-smart.jpg)
- [`3d2-mobile-smart.jpg`](evidence/3d-phase2/3d2-mobile-smart.jpg)
- [`3d2-desktop-fallback.jpg`](evidence/3d-phase2/3d2-desktop-fallback.jpg)

## 10. Limitaciones

- No se usan GLB/glTF externos en 3D-2; el catálogo es procedural y estilizado, no fotorrealista.
- La hoja de puerta se representa cerrada; no se aplica el giro de `swing`.
- Marcos, hojas y tiradores usan espesores visuales aproximados documentados.
- Si falta `sillMm`, no se genera alféizar.
- No se modelan techos, enchufes, molduras ni detalles de interiorismo.
- El modo inteligente atenúa por orientación de cámara, no mediante oclusión por raycasting.
- Las métricas se obtuvieron en Chrome headless; no sustituyen pruebas en dispositivos físicos de gama baja.
- No hay edición 3D, importación ni IA.
- No se modifican backend, API, PostgreSQL, contratos, optimizador ni editor 2D.
- El cierre se publica en `main` sin reescribir historial.

## 11. Conclusión

3D-2 convierte el visor en una representación arquitectónica reconocible y usable, manteniendo el snapshot canónico como única fuente de verdad y conservando intactos el editor 2D y todo el flujo funcional del producto.
