#!/bin/sh
set -e
alembic upgrade head
if [ "${DEMO_SEED:-false}" = "true" ]; then python -m app.seed --demo; else python -m app.seed; fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers
