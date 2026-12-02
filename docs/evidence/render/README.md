# Evidencia Render Free (0,1 CPU / 512 MB)

- `benchmark-before.json`: solver anterior dentro de un contenedor con
  `--cpus=0.1 --memory=512m`, mismo pool de 30 candidatos/mueble y 600 totales.
- `benchmark-after.json`: solver optimizado con el mismo límite de CPU/RAM.
- `service-benchmark.json`: jobs reales a través de la API con la API y el worker
  combinados en un solo contenedor limitado a 0,1 CPU / 512 MB.

Reproducción del solver:

```bash
docker run --rm --cpus=0.1 --memory=512m \
  -e LOCOLOCO_BENCH_ROOT=/app \
  -v "$PWD/scripts/render_benchmark.py:/tmp/render_benchmark.py:ro" \
  -v "$PWD/docs/evidence/render:/app/docs/evidence/render" \
  <imagen> /app/.venv/bin/python /tmp/render_benchmark.py --label after
```

Reproducción del servicio combinado (con PostgreSQL accesible y el proyecto de
ejemplo sembrado):

```bash
RENDER_API_URL=http://127.0.0.1:8100/api/v1 \
RENDER_CONTAINER=locoloco-render \
python scripts/render_service_benchmark.py
```

Los benchmarks no tocan la base de desarrollo. El stack E2E se detuvo después
de generar la evidencia.
