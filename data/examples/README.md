# Ejemplos

- `apartment_8_rooms_reference.json`: vivienda residencial de referencia con 7 estancias, 28 muebles y perímetro exterior continuo. Incluye salón-comedor, cocina, dos dormitorios, dos baños y pasillo/recibidor. Supera el validador P2 con 0 violaciones duras.
- `casa_moderna_3_dormitorios.json`: casa moderna con 7 zonas, 34 muebles y 120,97 m² útiles. Incluye salón-comedor y cocina abierta sin tabique opaco, tres dormitorios, un baño completo y recibidor distribuidor.
- `apartment_3_bedrooms.json`: vivienda sintética con 3 dormitorios, 2 baños, cocina, distribuidor y salón. Incluye 8 habitaciones, 13 muros y 36 muebles. Se conserva como fixture de regresión P2, con violaciones geométricas conocidas.

El archivo `apartment_8_rooms_reference.json` se mantiene con ese nombre por compatibilidad de rutas, aunque la planta actual tiene 7 habitaciones.

Para cargar ambas viviendas en el desplegable **PLANO** de la aplicación:

```powershell
.\.venv\Scripts\python.exe scripts\seed_example_project.py
```

El script crea el proyecto «Viviendas de ejemplo», importa las viviendas que falten y actualiza la cabeza con una nueva versión si el fixture local cambia. No duplica planos. «Vivienda clásica» queda como plano por defecto y «Vivienda moderna» se selecciona desde el desplegable.
