# SpaceMind web

Aplicación Angular 21 del monorepositorio. En P5 aloja el editor visual SVG de mobiliario y carga el fixture `apartment_8_rooms_reference.json` como plano de demostración.

Incluye:

- Visor SVG con capas de habitaciones, muros, huecos y muebles.
- Selección, arrastre, rotación, bloqueo y edición de medidas.
- Undo/redo, zoom, pan, ajuste a pantalla y selección de habitaciones.
- Inspector de propiedades, avisos locales y diseño responsive.

Comandos desde la raíz:

```powershell
npm run web:start
npm run web:test
npm run web:build
```

La cobertura Angular puede generarse con:

```powershell
npx ng test --watch=false --coverage
```

El arranque completo del entorno está documentado en el [README raíz](../../README.md).
