#!/bin/sh
# strapQ backend container entrypoint (Cloud Run + Render).
#
#   RUN_MIGRATIONS=true   run `alembic upgrade head` before starting; abort on failure.
#   PORT                  injected by Cloud Run / Render (default 8080).
#   WEB_CONCURRENCY       uvicorn worker processes (default 1).
#
# Any arguments replace the server command, e.g. a one-off job:
#   docker run … strapq-api alembic upgrade head
#   docker run … strapq-api python manage_admin.py grant you@example.com
set -eu

if [ "${RUN_MIGRATIONS:-false}" = "true" ]; then
    echo "[entrypoint] RUN_MIGRATIONS=true -> alembic upgrade head"
    if ! alembic upgrade head; then
        echo "[entrypoint] alembic upgrade head FAILED - refusing to start" >&2
        exit 1
    fi
    echo "[entrypoint] migrations complete"
fi

if [ "$#" -gt 0 ]; then
    exec "$@"
fi

exec uvicorn server:app \
    --host 0.0.0.0 \
    --port "${PORT:-8080}" \
    --proxy-headers \
    --forwarded-allow-ips="*" \
    --workers "${WEB_CONCURRENCY:-1}"
