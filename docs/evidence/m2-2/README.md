# Evidencia de restricciones físicas M2.2

Esta carpeta contiene la validación reproducible de las restricciones duras de
espacio de uso, aberturas, ventanas, pasos y circulación.

## Contenido

- `validation-results.json`: resultado de las dos viviendas, todas las
  redistribuciones por habitación, todos los pares de dormitorios en modo swap
  y los casos de M2.1.
- Los casos de entrada siguen en
  `docs/evidence/m2-optimization/cases/`: se reutilizan deliberadamente para
  comparar M2.1 y M2.2.

## Reproducción

```powershell
.venv\Scripts\python.exe scripts/m2_2_validate.py
```

El script es de solo lectura: no escribe en PostgreSQL, no arranca la UI y no
modifica datos de ejemplo.

## Qué comprueba

- `validate_plan_geometry`: validador final que usa el worker antes de publicar
  alternativas.
- `independent_functional_check`: comprobación Shapely separada del modelo
  CP-SAT que revalida:
  - huellas dentro de la habitación;
  - identidad del mobiliario y bloqueados;
  - espacios de uso ocupados o solapados;
  - puertas y pasos en ambos lados con la política de anchura real;
  - barrido de puertas;
  - ventanas por encima del antepecho.
- Estado de cada solución y de cada swap.
- Casos negativos: abertura compartida, puerta ancha, paso bloqueado, ventana
  bloqueada, clearance solapado y alcance vacío.

## Resultado de la última ejecución

- Vivienda clásica: 7/7 habitaciones con alternativas completas; 1/1 swap
  completo.
- Vivienda moderna: 6/7 habitaciones con alternativas completas; el hall no
  tiene muebles móviles y ahora devuelve `infeasible` sin alternativas; 3/3
  swaps completos.
- 30 alternativas generadas y 30 válidas para el validador final.
- 0 alternativas con incidencias funcionales independientes.
- Los casos negativos de M2.1 pasan a ser rechazados o corregidos por el
  solver; `passage_only` pasa a ser válido porque un paso ya cuenta como
  acceso.

## Lectura de las claves

- `engine_valid`: resultado de `validate_plan_geometry`.
- `engine_hard`: códigos duros del validador final.
- `functional`: códigos del checker independiente; vacío significa sin
  incidencias.
- `moves`: tipos de movimiento (`stay`, `move`, `swap`) de la alternativa.
- `status`/`reason`: estado del solver (`complete`, `partial`, `infeasible`).
