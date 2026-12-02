FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/tmp/uv-cache

RUN pip install --no-cache-dir uv==0.13.5

WORKDIR /app

COPY pyproject.toml uv.lock alembic.ini ./
COPY migrations migrations
COPY data data
COPY apps/api apps/api
COPY apps/worker apps/worker
COPY libs/python libs/python
COPY scripts scripts

RUN uv sync --frozen --no-dev --all-packages

RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["/app/.venv/bin/uvicorn", "locoloco_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
