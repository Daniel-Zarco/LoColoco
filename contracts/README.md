# Contratos

Artefactos generados desde los modelos Pydantic:

- `plan.schema.json`: contrato canónico `0.1.0`.
- `catalog.schema.json`: catálogo de mobiliario `2026.10`.

Regenerar:

```powershell
uv run python scripts/generate_contracts.py
```

Verificar deriva en CI:

```powershell
uv run python scripts/generate_contracts.py --check
```
