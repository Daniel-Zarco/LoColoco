# Backups M1 de la base de desarrollo

## Backup de la base limpia (publicación)

- Archivo: `backups/spacemind_dev_clean_20261126T155707Z.dump` (custom, gzip).
- SHA-256: `a609d625c574cdbc4dcae928a8c4e5c727fba71487dc03142ce7551c6fabdd8e`.
- Tamaño: 52.353 bytes.
- Manifiesto: `clean-manifest.json`.
- Restauración verificada en `spacemind_m1_clean_verify`: 1 proyecto, 2 planos,
  4 versiones, 28 habitaciones, 40 muros, 66 huecos, 124 muebles, 0
  redistribuciones/alternativas/jobs y 0 planos huérfanos.

## Backup previo a la limpieza

- Archivo: `backups/spacemind_dev_20261126T150157Z.dump` (formato custom de PostgreSQL, gzip).
- SHA-256: `b9ab6fe6c99f52ef63698806b45cb43edcb45ce8829720abe63bc1995f3f8ac9`.
- Tamaño: 1.321.963 bytes.
- Manifiesto con conteos y verificación: `manifest.json`.
- La carpeta `backups/` está ignorada por Git: el dump no se versiona.

## Verificación de integridad

```powershell
Get-FileHash backups/spacemind_dev_20261126T150157Z.dump -Algorithm SHA256
docker compose exec -T db pg_restore --list /tmp/spacemind_dev_20261126T150157Z.dump
```

## Verificación de restauración

Se restauró en la base temporal `spacemind_m1_verify_20261126` con conteos idénticos
al origen: 446 proyectos, 506 planos, 631 versiones, 4.810 habitaciones, 5.524 muros,
6.891 huecos, 18.022 muebles, 109 redistribuciones, 172 alternativas y 109 jobs.

El origen contiene 4 planos huérfanos que incumplen
`fk_plans_project_id_projects`. Por eso la restauración de verificación añadió esa FK
como `NOT VALID` únicamente en la base temporal. El dump no se modificó y no se borró
ningún registro. La base temporal se eliminó tras comprobar los conteos.

## Estado

Los 445 proyectos de prueba y los 4 planos huérfanos siguen en la base de desarrollo.
No se ha eliminado ni renombrado ningún registro adicional. Cualquier limpieza requiere
autorización expresa.
