# Ejemplos

- `apartment_3_bedrooms.json`: vivienda sintética con 3 dormitorios, 2 baños, cocina, distribuidor y salón. Incluye 8 habitaciones, 13 muros y 36 muebles. Se conserva como fixture de regresión P2, con violaciones geométricas conocidas.
- `apartment_8_rooms_reference.json`: plano de referencia geométrica con 8 habitaciones y 28 muebles; supera el validador P2 con 0 violaciones duras. Puede tener avisos de calidad.

Ambos pueden importarse con `POST /api/v1/projects/{id}/plans/import`.
