# Limpieza definitiva M1

Autorizada expresamente para los 445 proyectos marcados `is_test=true` y para
los 4 planos huérfanos analizados. No se borró ningún proyecto legítimo.

## Protección previa

- Backup: `backups/spacemind_dev_20261126T150157Z.dump`,
  SHA-256 `b9ab6fe6c99f52ef63698806b45cb43edcb45ce8829720abe63bc1995f3f8ac9`.
- Inventario: `docs/evidence/m1-inventory/projects.csv` y `orphan-plans.csv`,
  checksums verificados contra el manifiesto.
- Proyecto protegido: `Viviendas de ejemplo`
  (`01a1e8ef-a12d-7354-bc2f-03b7732ae338`), con sus 2 planos, 2 versiones y
  hashes `6901f224…` y `93c143a2…`.

## Planos huérfanos

Los 4 planos no tenían proyecto, usaban los nombres antiguos de las dos
viviendas de ejemplo, se crearon a las 09:47 y 09:55 (antes del seed legítimo
de las 09:56) y sus versiones tenían los hashes de los fixtures de ejemplo.
Se confirmaron como restos de importaciones/seed de pruebas y se eliminaron.

## Conteos

| Tabla               |  Antes | Después |
| ------------------- | -----: | ------: |
| projects            |    446 |       1 |
| plans               |    506 |       2 |
| plan_versions       |    631 |       2 |
| rooms               |  4.810 |      14 |
| walls               |  5.524 |      20 |
| openings            |  6.891 |      33 |
| furniture_instances | 18.022 |      62 |
| redistributions     |    109 |       0 |
| alternatives        |    172 |       0 |
| jobs                |    109 |       0 |
| furniture_catalog   |     26 |      26 |

Registros eliminados: 445 proyectos, 504 planes (incluidos los 4 huérfanos),
629 versiones, 4.796 habitaciones, 5.504 muros, 6.858 huecos, 17.960 muebles,
109 redistribuciones, 172 alternativas, 109 jobs y 1.331 movimientos.

## Integridad

- Triggers de inmutabilidad deshabilitados solo para la transacción y
  reahabilitados antes del commit.
- FK `fk_plans_project_id_projects` reconstruida y validada.
- Todas las FKs quedaron `convalidated=true`; 0 violaciones en las
  comprobaciones de integridad.
- Catálogo global intacto (26 elementos).

## Seed y residuos

- El seed se ejecutó dos veces: la primera actualizó las dos viviendas a v2
  (4 versiones en total), la segunda no creó nada nuevo. No duplica proyectos
  ni planos.
- Playwright E2E se ejecutó solo contra el stack aislado; la base de desarrollo
  permaneció con 1 proyecto, 2 planos y 4 versiones.

El informe completo está en `report.json`; el ensayo previo está en
`rehearsal-report.json`.
