#!/bin/sh
# Render Free start command: migrate once (retrying a Neon cold start), then
# run the API and the worker together under the supervisor.
set -eu

attempt=1
while [ "$attempt" -le 5 ]; do
  if /app/.venv/bin/alembic upgrade head; then
    break
  fi
  if [ "$attempt" -eq 5 ]; then
    echo "alembic upgrade failed after 5 attempts" >&2
    exit 1
  fi
  attempt=$((attempt + 1))
  sleep 5
done

exec /app/.venv/bin/python -m locoloco_api.supervisor
