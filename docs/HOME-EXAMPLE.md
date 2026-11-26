# Vivienda de ejemplo residencial

| Campo        | Valor                                                   |
| ------------ | ------------------------------------------------------- |
| Fecha        | 2026-11-17                                              |
| Fixture      | `data/examples/apartment_8_rooms_reference.json`        |
| Copia web    | `apps/web/public/data/apartment_8_rooms_reference.json` |
| Unidades     | Milímetros                                              |
| Estancias    | 7                                                       |
| Muebles      | 28                                                      |
| Perímetro    | 11.400 × 9.800 mm                                       |
| Altura libre | 2.600 mm                                                |
| Backend      | Sin cambios                                             |

El nombre del archivo se conserva por compatibilidad de rutas, aunque la planta actual tiene 7 estancias.

## 1. Distribución

La vivienda es un rectángulo compacto con cerramiento exterior continuo y un pasillo central de 1,4 m que recorre toda la profundidad. La entrada principal está en la fachada sur.

```
Norte
┌──────────────────────────────┬──────────────────────────────┐
│ Salón-comedor                │ Cocina                       │
│ 5.200 × 5.650                │ 4.400 × 2.950                │
├──────────────┬───────────────┼──────────────────────────────┤
│ Dorm. secund.│ Pasillo       │ Dormitorio principal         │
│ 5.200 × 2.500│ 1.400 × 9.600 │ 4.400 × 4.250                │
├──────────────┤               ├──────────────────────────────┤
│ Baño secund. │               │ Baño principal               │
│ 5.200 × 1.250│               │ 4.400 × 2.200                │
└──────────────┴───────────────┴──────────────────────────────┘
Sur / entrada
```

El esquema es orientativo: los muros interiores ocupan 100 mm y los exteriores 200 mm.

## 2. Superficies

| Estancia              | ID             | Dimensiones interiores |    Superficie |
| --------------------- | -------------- | ---------------------: | ------------: |
| Salón-comedor         | `room_living`  |       5.200 × 5.650 mm |      29,38 m² |
| Cocina                | `room_kitchen` |       4.400 × 2.950 mm |      12,98 m² |
| Dormitorio principal  | `room_bed_1`   |       4.400 × 4.250 mm |      18,70 m² |
| Dormitorio secundario | `room_bed_2`   |       5.200 × 2.500 mm |      13,00 m² |
| Baño principal        | `room_bath_1`  |       4.400 × 2.200 mm |       9,68 m² |
| Baño secundario       | `room_bath_2`  |       5.200 × 1.250 mm |       6,50 m² |
| Pasillo/recibidor     | `room_hall`    |       1.400 × 9.600 mm |      13,44 m² |
| **Total útil**        |                |                        | **103,68 m²** |

Superficie interior entre caras: 11.200 × 9.600 mm = 107,52 m². La diferencia corresponde a los tabiques interiores.

## 3. Cerramiento y tabiques

### Cerramiento exterior

Cuatro muros de 200 mm forman un perímetro cerrado:

- Norte: `(0, 0)` → `(11.400, 0)`.
- Este: `(11.400, 0)` → `(11.400, 9.800)`.
- Sur: `(11.400, 9.800)` → `(0, 9.800)`.
- Oeste: `(0, 9.800)` → `(0, 0)`.

### Tabiques interiores

- `wall_hall_west`: pasillo con salón, dormitorio secundario y baño secundario.
- `wall_hall_east`: pasillo con cocina, dormitorio principal y baño principal.
- `wall_living_south`: salón con dormitorio secundario.
- `wall_bed_2_bath_2`: dormitorio secundario con baño secundario.
- `wall_kitchen_south`: cocina con dormitorio principal.
- `wall_bed_1_bath_1`: dormitorio principal con baño principal.

No hay muros duplicados ni habitaciones aisladas. Todas las estancias comparten tabiques o cerramiento con sus vecinas.

## 4. Puertas

| Puerta           | Estancia servida      |    Hueco | Altura | Ubicación           |
| ---------------- | --------------------- | -------: | -----: | ------------------- |
| `door_hall_main` | Pasillo/recibidor     | 1.000 mm |  2.200 | Fachada sur         |
| `door_living`    | Salón-comedor         | 1.000 mm |  2.100 | Tabique del pasillo |
| `door_kitchen`   | Cocina                |   900 mm |  2.100 | Tabique del pasillo |
| `door_bed_1`     | Dormitorio principal  |   900 mm |  2.100 | Tabique del pasillo |
| `door_bed_2`     | Dormitorio secundario |   900 mm |  2.100 | Tabique del pasillo |
| `door_bath_1`    | Baño principal        |   800 mm |  2.100 | Tabique del pasillo |
| `door_bath_2`    | Baño secundario       |   800 mm |  2.100 | Tabique del pasillo |

Todas las puertas interiores abren desde el pasillo. La puerta de entrada abre directamente al recibidor.

## 5. Ventanas

| Ventana                | Estancia              |    Hueco | Altura | Antepecho | Fachada |
| ---------------------- | --------------------- | -------: | -----: | --------: | ------- |
| `window_living_north`  | Salón-comedor         | 1.800 mm |  1.400 |    900 mm | Norte   |
| `window_living_west`   | Salón-comedor         | 1.500 mm |  1.400 |    900 mm | Oeste   |
| `window_kitchen_north` | Cocina                | 1.500 mm |  1.400 |    900 mm | Norte   |
| `window_kitchen_east`  | Cocina                | 1.200 mm |  1.300 |    900 mm | Este    |
| `window_bed_1_east`    | Dormitorio principal  | 1.800 mm |  1.400 |    900 mm | Este    |
| `window_bed_2_west`    | Dormitorio secundario | 1.200 mm |  1.300 |    900 mm | Oeste   |
| `window_bath_1_east`   | Baño principal        |   900 mm |    700 |  1.400 mm | Este    |
| `window_bath_2_south`  | Baño secundario       | 1.200 mm |    700 |  1.400 mm | Sur     |

Todas las ventanas están en muros exteriores. El pasillo no tiene ventana y se ilumina mediante las estancias conectadas.

## 6. Mobiliario

| Estancia              | Muebles | Piezas principales                                                                |
| --------------------- | ------: | --------------------------------------------------------------------------------- |
| Salón-comedor         |       8 | Sofá, sillón, mesa de centro, mesa de comedor, 2 sillas, mueble de TV, estantería |
| Cocina                |       5 | Frigorífico, cocina, encimera, fregadero, lavavajillas                            |
| Dormitorio principal  |       4 | Cama 160, mesilla, armario 2 puertas, cómoda                                      |
| Dormitorio secundario |       4 | Cama 135, mesilla, armario 1 puerta, cómoda                                       |
| Baño principal        |       3 | Inodoro, lavabo, ducha 900                                                        |
| Baño secundario       |       3 | Inodoro, lavabo, ducha 900                                                        |
| Pasillo/recibidor     |       1 | Armario de recibidor                                                              |
| **Total**             |  **28** |                                                                                   |

El mobiliario respeta dimensiones, orientación, paredes, huecos y zonas de acceso. Las camas y armarios principales permanecen bloqueados como referencias del optimizador.

## 7. Validación geométrica

| Comprobación                             | Resultado |
| ---------------------------------------- | --------- |
| `PlanDocument` canónico                  | Válido    |
| Violaciones duras                        | 0         |
| Solapes de mobiliario                    | 0         |
| Habitaciones no rectangulares            | 0         |
| Puertas con estancia servida             | 7 / 7     |
| Puertas de paso ≥ 800 mm                 | Sí        |
| Ventanas en fachada exterior             | 8 / 8     |
| Cerramiento exterior continuo            | Sí        |
| Habitaciones aisladas                    | 0         |
| Circulación conectada en todas las salas | Sí        |
| Pasillo mínimo de 600 mm                 | Sí        |
| Perímetro cubierto por muros             | Sí        |
| Solapes entre habitaciones               | 0         |
| Avisos de calidad de clearances          | 9         |

Los 9 avisos de calidad corresponden a solapes de clearance entre sillas/mesa, mesillas/cama y armario/cama. No son violaciones duras ni bloquean el optimizador.

### Tests añadidos

`tests/unit/test_reference_home.py` comprueba:

- Programa esperado: 7 estancias y 28 muebles.
- Superficies dentro de rangos coherentes.
- Cerramiento exterior continuo de cuatro muros.
- Todos los límites de las habitaciones cubiertos por muros.
- Aberturas dentro de la longitud real de cada muro.
- Ventanas solo en muros de fachada.
- Puertas funcionales y con estancia servida.
- Conectividad de todas las estancias mediante puertas.
- Ausencia de solapes entre habitaciones.
- Validador geométrico sin violaciones duras y con circulación válida.

## 8. Revisión 2D y 3D

La planta 2D muestra muros continuos, tabiques compartidos, puertas con hueco real y ventanas en fachada. El pasillo conecta visualmente todas las estancias.

En 3D se revisaron:

- Vista isométrica con paredes inteligentes.
- Vista isométrica con paredes completas para comprobar el cerramiento.
- Vista cenital para comparar la planta con el JSON canónico.

No se modificó el motor 3D. Se mantienen los modos Inteligente, Completo y Sin paredes, la selección, el arrastre, la rotación y el bloqueo existentes.

## 9. Evidencias

| Archivo                                               | Contenido                              |
| ----------------------------------------------------- | -------------------------------------- |
| `evidence/home-example/01-planta-2d.jpg`              | Planta 2D con estancias y mobiliario   |
| `evidence/home-example/02-3d-isometrica.jpg`          | 3D isométrico con paredes inteligentes |
| `evidence/home-example/03-3d-isometrica-completa.jpg` | 3D isométrico con cerramiento completo |
| `evidence/home-example/04-3d-cenital.jpg`             | 3D cenital                             |

## 10. Pruebas ejecutadas

| Comprobación                              | Resultado                     |
| ----------------------------------------- | ----------------------------- |
| Python unitarias, contratos e integración | **126 tests passed**          |
| Nuevo test de vivienda                    | **7 tests passed**            |
| Angular unitarias                         | **126 tests passed**          |
| Playwright E2E                            | **15 tests passed en 53,8 s** |
| Axe WCAG A/AA                             | **0 violaciones**             |
| Typecheck web/E2E                         | Correcto                      |
| ESLint                                    | Correcto                      |
| Build de producción                       | Correcto                      |
| Backend, API, contratos y solver          | Sin cambios                   |

## 11. Archivos modificados

- `data/examples/apartment_8_rooms_reference.json`
- `apps/web/public/data/apartment_8_rooms_reference.json`
- `data/examples/README.md`
- `tests/unit/test_reference_home.py`
- `tests/unit/test_geometry.py`
- `tests/unit/test_solver_candidates.py`
- `tests/unit/test_solver_optimization.py`
- `tests/integration/test_redistributions_api.py`
- `e2e/mvp-flow.spec.ts`
- `e2e/recovery.spec.ts`
- `e2e/hardening.spec.ts`
- `e2e/viewer3d.spec.ts`
- `README.md`
- `apps/web/README.md`
- `docs/HOME-EXAMPLE.md`
- `docs/evidence/home-example/`

No se han modificado contratos de API, backend, algoritmos del optimizador ni planos guardados por usuarios. Incluido en la publicación de M1.
