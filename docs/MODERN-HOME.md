# Vivienda moderna

| Campo              | Valor                                                   |
| ------------------ | ------------------------------------------------------- |
| Fixture            | `data/examples/casa_moderna_3_dormitorios.json`         |
| Copia web          | `apps/web/public/data/casa_moderna_3_dormitorios.json`  |
| Superficie útil    | **120,97 m²**                                           |
| Estancias          | 7 zonas funcionales                                     |
| Muebles            | 34                                                      |
| Perímetro exterior | 12.400 × 10.400 mm                                      |
| Altura libre       | 2.700 mm                                                |
| Estilo             | Contemporáneo, madera clara, paredes blancas y cerámica |

## Distribución

| Zona                    | ID             |      Dimensiones |    Superficie |
| ----------------------- | -------------- | ---------------: | ------------: |
| Salón-comedor           | `room_living`  | 8.900 × 4.000 mm |      35,60 m² |
| Cocina abierta          | `room_kitchen` | 3.300 × 4.000 mm |      13,20 m² |
| **Salón + cocina**      |                |                  |  **48,80 m²** |
| Dormitorio principal    | `room_bed_1`   | 5.500 × 3.800 mm |      20,90 m² |
| Dormitorio secundario 1 | `room_bed_2`   | 4.850 × 2.700 mm |      13,10 m² |
| Dormitorio secundario 2 | `room_bed_3`   | 5.500 × 2.200 mm |      12,10 m² |
| Baño único              | `room_bath_1`  | 4.850 × 3.300 mm |      16,00 m² |
| Recibidor/pasillo       | `room_hall`    | 1.650 × 6.100 mm |      10,06 m² |
| **Total útil**          |                |                  | **120,97 m²** |

La cocina y el salón comparten el mismo espacio: no existe un tabique opaco entre ambos. La transición se resuelve con una partición técnica de 100 mm cuyos dos vanos completos cubren los 4.000 mm de longitud y los 2.700 mm de altura, sin dintel ni muro residual. El mobiliario y los materiales distinguen las zonas sin cerrarlas.

## Arquitectura

- Perímetro exterior cerrado de cuatro muros de 200 mm.
- Tabiques interiores de 100 mm.
- Pasillo central de 1,65 m que distribuye los tres dormitorios, el baño y el salón.
- Puerta de entrada en la fachada sur.
- Ventanas grandes en salón, cocina y dormitorios; ventanas altas en el baño.
- Cocina abierta con isla, encimera, fregadero, cocina, frigorífico y lavavajillas.
- Dormitorio principal con cama doble, dos mesillas, armario de dos puertas y cómoda.
- Secundario 1 con cama, armario, escritorio y silla.
- Secundario 2 con cama individual, armario, cómoda y estantería.
- Baño con bañera, ducha, inodoro y lavabo doble.
- Recibidor libre de mobiliario para preservar el paso.

## Aberturas

- **8 puertas**: entrada, acceso al salón, dos vanos de cocina-salón y puertas a los tres dormitorios y al baño.
- **10 ventanas**: salón norte/oeste, cocina norte/este, baño este, dormitorios en fachadas este, sur y oeste.
- Todas las ventanas están en muros exteriores.
- Anchuras de paso entre 800 y 1.000 mm.

## Validación

- `PlanDocument` válido.
- **0 violaciones duras**.
- **0 solapes** de mobiliario ni entre habitaciones.
- Todas las estancias con circulación conectada y pasillo mínimo de 600 mm.
- Aberturas dentro de la longitud real de cada muro.
- Ventanas solo en fachadas.
- 13 avisos de calidad de clearances, sin bloqueos duros.

## Integración en la aplicación

El script `scripts/seed_example_project.py` crea el proyecto «Viviendas de ejemplo» con las dos viviendas:

1. `Vivienda clásica`
2. `Vivienda moderna`

Ambas aparecen en el desplegable **PLANO**. El cambio de plano usa la confirmación existente si hay cambios sin guardar y sustituye por completo documento, habitaciones, mobiliario, selección e historial de versiones.

## Evidencias

- `docs/evidence/home-example/01-planta-2d.jpg`
- `docs/evidence/home-example/02-3d-isometrica.jpg`
- `docs/evidence/home-example/03-3d-isometrica-completa.jpg`
- `docs/evidence/home-example/04-3d-cenital.jpg`
- `docs/evidence/modern-home/01-planta-2d.jpg`
- `docs/evidence/modern-home/02-3d-isometrica.jpg`
- `docs/evidence/modern-home/03-3d-isometrica-completa.jpg`
- `docs/evidence/modern-home/04-3d-cenital.jpg`

## Pruebas

- `tests/unit/test_modern_home.py`
- `tests/contracts/test_web_fixture.py`
- `e2e/examples.spec.ts`
- `tests/unit/test_solver_swap.py` y suite del optimizador con los dos dormitorios secundarios.

## Validación ejecutada

| Comprobación                              | Resultado                     |
| ----------------------------------------- | ----------------------------- |
| Python unitarias, contratos e integración | **126 tests passed**          |
| Angular unitarias                         | **126 tests passed**          |
| Playwright E2E                            | **15 tests passed en 53,8 s** |
| Axe WCAG A/AA                             | **0 violaciones**             |
| Typecheck, ESLint, Prettier y build       | Correcto                      |
