# Estado de P1 — Contrato, catálogo y persistencia

| Campo | Valor |
|---|---|
| Fecha | 2026-10-26 |
| Estado | Completado para el alcance P1 |
| Alcance | JSON canónico, catálogo, PostgreSQL/Alembic, repositorios, versionado y API |
| P2+ | No iniciado |

## 1. Implementado

- Modelos Pydantic estrictos para proyecto, plan, versión, habitación, muro, hueco, mueble, poses, clearances y catálogo.
- Coordenadas y dimensiones en milímetros enteros; se rechazan floats.
- JSON canónico `0.1.0` con validación estructural, referencias, rectángulos alineados a ejes, alturas, huecos y límites.
- Hash SHA-256 canónico e independiente del orden de arrays; incluye la metadata canónica (`source`, `notes`, `createdAt`) y excluye los metadatos operativos de BD. El hash estructural separado queda reservado para la inmutabilidad.
- Catálogo `data/catalog/furniture-catalog.json` versión `2026.10` con 26 muebles genéricos rectangulares.
- Vivienda de ejemplo `data/examples/apartment_3_bedrooms.json`: 3 dormitorios, 2 baños, cocina, distribuidor y salón; 8 habitaciones, 13 muros y 36 muebles.
- Persistencia PostgreSQL + JSONB con UUIDv7, claves canónicas estables y migraciones Alembic.
- `plan_versions.metadata` conserva la metadata canónica; se reconstruye en exportación y se versiona. Los campos operativos (`version_no`, `parent_version_id`, `created_at`, `created_by`, `source_ref`, `note`) quedan separados.
- Protección de pruebas destructivas: URL explícita, PostgreSQL local, base `_test`, sin `prod` y distinta de la base de desarrollo.
- Triggers que impiden `UPDATE` y `DELETE` sobre versiones y sus snapshots.
- Repositorios de proyectos, catálogo, planes y versiones.
- API `/api/v1`: meta, proyectos, importación, consulta de plan, historial, guardado de versión hija, validación, exportación y catálogo.
- Contratos generados: `contracts/plan.schema.json` y `contracts/catalog.schema.json`.
- Datos de ejemplo, pruebas unitarias, de contrato y de integración.

## 2. Validaciones

| Comprobación | Resultado |
|---|---|
| `uv run ruff check .` | OK |
| `uv run ruff format --check .` | OK, 64 archivos |
| `uv run mypy` | OK, 31 archivos fuente |
| `uv run pytest` | **57 passed** |
| Cobertura Python | **93 %** |
| Contratos generados | OK sin deriva |
| `npm run lint:js` | OK |
| `npm run format:js:check` | OK |
| `npm run typecheck:js` | OK |
| `npm run web:test` | 2 tests |
| `npm run web:build` | OK |
| `npm audit` | 0 vulnerabilidades |
| `docker compose build` | OK |
| `docker compose up` | `migrate` exit 0; `db`, `api` y `web` healthy; worker activo |
| `alembic current` | `672e4600b606 (head)` |
| Importación de la vivienda de ejemplo | 201; 8 habitaciones y 36 muebles |
| `POST /plan-versions/{id}/validate` | 200, válido |
| Exportación | 200, JSON canónico |
| Versión hija | 201, `versionNo=2`, padre correcto |
| Metadata canónica | Conservada en importación, exportación y versión hija |
| Guard de tests destructivos | URL insegura abortada antes de migrar/truncar |
| Inmutabilidad en PostgreSQL | `UPDATE`/`DELETE` rechazados por trigger |
| Límites configurables | Rechazo `SCOPE_EXCEEDED` al bajar el límite |
| Catálogo desconocido | Rechazo `CATALOG_INVALID` |
| P0 `/health`, `/ready` y proxy web | 200 |

Las pruebas de integración usan una base separada:

```powershell
docker compose exec db createdb -U spacemind spacemind_test
$env:SPACEMIND_TEST_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5433/spacemind_test"
uv run pytest -m integration
```

## 3. Limitaciones y pendientes

- No se ha implementado solver, optimización, jobs de redistribución, IA ni editor visual (P2+).
- La UI Angular sigue siendo la portada de P0; los endpoints P1 se validan por API.
- La validación P1 es estructural; contención, colisiones, clearances, accesos y circulación pertenecen a P2.
- Los metadatos operativos se guardan en columnas propias y no contaminan el JSON canónico ni su hash.
- Aviso no bloqueante de Starlette/TestClient recomendando `httpx2`.
- Las pruebas de integración truncan la base de test; el guard exige URL explícita, host local, sufijo `_test`, ausencia de `prod` y diferencia con la base de desarrollo. Ante cualquier duda aborta antes de migrar o truncar.

## 4. Estado

P1 queda cerrado para el alcance solicitado con un commit en `main`. No se hace push. P2 no se ha iniciado.
