# Evidencia de la auditoría M2.1

Esta carpeta contiene la evidencia reproducible de la auditoría del motor de
redistribución. No se ha modificado lógica de producción ni se ha escrito en
PostgreSQL.

## Contenido

- `audit-results.json`: resultados completos de las dos viviendas, los casos
  sintéticos y las pruebas de rendimiento/determinismo.
- `cases/`: planes sintéticos adicionales. Cada archivo es un `PlanDocument`
  canónico válido salvo `irregular_l_shape.json`, que se conserva precisamente
  como evidencia del límite del contrato actual (4 vértices alineados a los
  ejes).

## Reproducción

Desde la raíz del repositorio:

```powershell
.venv\Scripts\python.exe scripts/m2_audit.py --scope all
```

El script es de solo lectura: carga el catálogo canónico, las dos viviendas de
`data/examples/` y los casos de `cases/`, ejecuta la API pública del solver en
proceso y escribe `audit-results.json`.

Para ejecutar solo una parte:

```powershell
.venv\Scripts\python.exe scripts/m2_audit.py --scope homes
.venv\Scripts\python.exe scripts/m2_audit.py --scope synthetic
```

## Comprobaciones independientes

El script no confía únicamente en `validate_plan_geometry`. Añade un checker
Shapely separado que comprueba:

- huellas fuera de la habitación y compatibilidad de tipo;
- solapes de huellas;
- muebles bloqueados que cambian de habitación/pose;
- zonas de uso (`clearance`) ocupadas por otros muebles;
- solape entre zonas de uso de dos muebles distintos;
- puertas y pasos protegidos en **ambos lados** y con el **ancho completo**
  de la abertura;
- ventanas bloqueadas por muebles por encima del antepecho;
- orientación de muebles con afinidad de pared (`front` fuera de la
  habitación);
- distancias de compañía (silla-mesa, mesilla-cama, mesa de centro-sofá).

Las zonas de puerta del checker independiente son deliberadamente
conservadoras: usan el ancho completo de la abertura y una profundidad de
`door_clearance_mm`; no modelan la hoja de la puerta con precisión milimétrica.
Los casos sintéticos hacen explícito el hueco que el validador actual no
detecta.

## Lectura de los resultados

- `homes.*.rooms.*.alternatives.*.independent`: comprobaciones del checker
  independiente para cada alternativa.
- `...baseline_independent`: las mismas comprobaciones sobre el plano de
  entrada, antes de redistribuir.
- `clearance_overlap_count_selected`: pares zona-de-uso/huella dentro de las
  habitaciones seleccionadas.
- `clearance_use_conflict_count_selected`: pares de zonas de uso de dos muebles
  distintos que se solapan.
- `door_block_count_selected`: muebles dentro de una puerta protegida en
  cualquier lado y con el ancho completo.
- `passage_block_count_selected`: lo mismo para `passage`.
- `front_outside_selected`: muebles con afinidad `back` cuyo frente mira fuera
  de la habitación.
- `synthetic.*.solve_unpruned` y `synthetic.*.solve` en el caso de poda:
  comparan la búsqueda completa con la búsqueda podada.

## Nota sobre el alcance

La auditoría mide funcionalidad geométrica y de uso, no estética. No se ha
rediseñado la UI, no se ha cambiado el contrato público y no se ha hecho commit
ni push.
