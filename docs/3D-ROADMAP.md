# Roadmap 3D de LoColoco

| Campo     | Valor                                                |
| --------- | ---------------------------------------------------- |
| Estado    | 3D-1 y 3D-2 completadas                              |
| Base      | Angular 21 + Three.js 0.180                          |
| Principio | El snapshot canónico 2D es la única fuente de verdad |
| Backend   | Sin cambios                                          |

## Objetivo

Incorporar progresivamente una visualización tridimensional realista de la vivienda existente sin alterar el editor 2D, la API, el optimizador, los jobs, las versiones ni las validaciones.

## Fases

### 3D-1 — Visor tridimensional

Completada.

- Carga diferida del visor y selector 2D / 3D.
- Suelos, muros, puertas, ventanas y mobiliario desde el snapshot canónico.
- Cámara ortográfica isométrica y cenital.
- Ajuste automático, resize, limpieza WebGL y fallback 2D.

### 3D-2 — Mobiliario realista y visualización arquitectónica

Completada.

- Mobiliario procedural reconocible por tipología.
- Materiales PBR de madera, cerámica, tela, metal y cristal.
- Texturas procedurales de madera y cerámica sin recursos externos.
- Modos de paredes: Inteligente, Completo y Sin paredes.
- Puertas con marco y hoja; ventanas con marco, cristal y alféizar cuando existe.
- Iluminación equilibrada, sombras suaves y outlines ámbar para muebles bloqueados.
- Caché de geometrías y materiales, sombras estáticas y métricas de rendimiento.

### 3D-3 — Catálogo GLB y materiales avanzados

Planificada.

- Pipeline de modelos glTF/GLB optimizados con licencias verificadas.
- Catálogo de mallas por `catalogId` con fallback procedural.
- Materiales PBR con texturas y variantes de acabado.
- Instancing y LOD para viviendas grandes.
- Validación automática de huella y altura de mallas.

### 3D-4 — Interacción y edición 3D

Planificada.

- Selección de mobiliario en 3D.
- Edición controlada y sincronización con el editor 2D.
- Comparación visual de alternativas en 3D.
- Accesibilidad ampliada para manipulación espacial.

### 3D-5 — Rendimiento y entrega

Planificada.

- Presupuesto de draw calls, triángulos y memoria en CI.
- Carga progresiva por estancias.
- Compresión de mallas y texturas.
- Métricas desktop/móvil y pruebas de estrés.

## Fuera de alcance de 3D-2

- Edición de mobiliario en 3D.
- Importación de archivos.
- Reconocimiento mediante IA.
- Cambios en backend, contratos o solver.
- Sustitución del editor 2D.

## Restricciones permanentes

- El visor consume el `PlanDocument` canónico sin duplicar datos.
- Las unidades de entrada siguen siendo milímetros.
- Las dimensiones ausentes no se inventan.
- Los modelos deben respetar huella, orientación y altura canónicas.
- El modo 2D debe seguir disponible si WebGL falla.
- Los recursos WebGL deben liberarse al desmontar el visor.
