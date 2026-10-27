# Renombrado de SpaceMind a LoColoco

LoColoco es el nombre oficial del producto, los paquetes y la interfaz. El cambio conserva el historial Git, los datos y los contratos JSON.

## Cambios aplicados

- Marca visible: `SpaceMind` → `LoColoco`.
- Paquetes Python: `spacemind-*` → `locoloco-*`.
- Módulos Python: `spacemind_*` → `locoloco_*`.
- Aplicaciones: `spacemind_api` → `locoloco_api` y `spacemind_worker` → `locoloco_worker`.
- Paquete Angular: `@spacemind/web` → `@locoloco/web`.
- Variables de entorno canónicas: `SPACEMIND_*` → `LOCOLOCO_*`.
- Variables CSS: `--sm-*` → `--lc-*`.
- Docker Compose project: `locoloco` con contenedores `locoloco-*`.
- Título, metadatos, README y documentación de fases.

## Excepciones técnicas deliberadas

| Elemento | Valor conservado | Motivo |
|---|---|---|
| Base de datos PostgreSQL | `spacemind` | Evitar pérdida de datos y romper conexiones existentes |
| Usuario PostgreSQL | `spacemind` | El rol y sus permisos ya existen en el volumen |
| Contraseña local de desarrollo | `spacemind_dev` | Compatibilidad con el volumen existente |
| Volumen Docker | `spacemind_postgres_data` | Reutilizar los datos actuales sin migración destructiva |
| Variables antiguas | `SPACEMIND_*` | Fallback de compatibilidad en API, worker y tests |
| Función SQL histórica | `spacemind_reject_mutation()` | La migración inicial se conserva; una migración posterior la renombra |
| Repositorio remoto GitHub | `Daniel-Zarco/SpaceMind` | El nombre externo no se modifica desde el repositorio local |
| Historial Git | Mensajes anteriores con `SpaceMind` | No se reescribe el historial |
| Ruta local del checkout | `.../SpaceMind` | El nombre del directorio de trabajo no forma parte del producto |

Docker Compose puede mostrar un aviso de que el volumen fue creado por el proyecto `spacemind`; es intencionado y el volumen se reutiliza sin cambios.

La migración `b1e2f3a4c5d6` renombra `spacemind_reject_mutation()` a `locoloco_reject_mutation()` y actualiza el mensaje, conservando los triggers y los datos existentes.

## Compatibilidad

- Los contratos JSON, IDs canónicos, endpoints, tablas, columnas y migraciones anteriores no cambian.
- `LOCOLOCO_*` es el prefijo preferente; `SPACEMIND_*` sigue aceptándose como fallback en ejecución local.
- El nuevo nombre recomendado para la base de tests es `locoloco_test`; una base existente `spacemind_test` sigue funcionando mediante la variable antigua.
