# Roadmap 3D de LoColoco

| Campo     | Valor                                                |
| --------- | ---------------------------------------------------- |
| Estado    | 3D-1, 3D-2 y 3D-3 completadas                        |
| Base      | Angular 21 + Three.js 0.180                          |
| Principio | El snapshot canónico 2D es la única fuente de verdad |
| Backend   | Sin cambios                                          |

## Objetivo

Incorporar progresivamente una visualización y edición tridimensional de la vivienda existente sin alterar el editor 2D, la API, el optimizador, los jobs, las versiones ni las validaciones.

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
- Materiales PBR y texturas procedurales sin recursos externos.
- Modos de paredes: Inteligente, Completo y Sin paredes.
- Marcos, hojas, cristales y alféizares.
- Iluminación equilibrada, sombras suaves y outlines de bloqueo.
- Caché de geometrías y materiales, sombras estáticas y métricas.

### 3D-3 — Edición interactiva del mobiliario

Completada.

- Selección por raycasting, incluyendo submeshes.
- Inspector compartido entre 2D y 3D.
- Arrastre sobre el suelo con conversión a milímetros canónicos.
- Ajuste de 50 mm, límites y validaciones existentes.
- Rotación en incrementos de 90° y bloqueo/desbloqueo.
- Undo/redo, detección de cambios y guardado explícito.
- Actualización incremental de poses sin reconstruir la escena.
- Compatibilidad con ratón, teclado y selección táctil.

### 3D-4 — Catálogo GLB y materiales avanzados

Planificada.

- Pipeline de modelos glTF/GLB optimizados con licencias verificadas.
- Catálogo de mallas por `catalogId` con fallback procedural.
- Materiales PBR con texturas y variantes de acabado.
- Instancing y LOD para viviendas grandes.
- Validación automática de huella y altura de mallas.

### 3D-5 — Interacción avanzada y rendimiento

Planificada.

- Gizmos de transformación y rotación libre.
- Comparación visual de alternativas en 3D.
- Sincronización de cámara entre 2D y 3D.
- Presupuesto de rendimiento en CI y pruebas de estrés.

## Fuera de alcance de 3D-3

- Edición de muros, puertas, ventanas o suelos.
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
