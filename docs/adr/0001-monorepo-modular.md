# ADR-0001: monorepositorio modular

## Estado

Aceptado en P0.

## Contexto

El MVP necesita separar dominio, geometría, solver, persistencia, API, worker y web sin introducir infraestructura prematura. La arquitectura v0.3 ya fija un monorepositorio con paquetes Python y una aplicación Angular.

## Decisión

- Un único repositorio con `apps/` y `libs/`.
- Workspace de Python gestionado con `uv`; paquetes instalables con `hatchling`.
- Workspace npm para `apps/web`; las librerías TypeScript se incorporarán en P1/P5.
- `spacemind_domain` no depende de infraestructura.
- `spacemind_solver` es una librería independiente; la API no lo importa.
- El worker es el único proceso que podrá invocar el solver en fases posteriores.
- `spacemind_vision` queda aislado y no se importa desde el núcleo.

## Consecuencias

- Los límites de dependencia se pueden verificar en CI.
- El solver se puede probar sin PostgreSQL ni HTTP.
- La extracción futura de servicios no requiere reescribir el dominio.
- P0 crea paquetes vacíos; la lógica llega en P1+.
