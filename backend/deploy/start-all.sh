#!/usr/bin/env bash
# Runs the API, the worker and the scheduler in one container, for a host that gives only one
# service for free (Render; see docs/hosting.md). On a proper server they run as three services,
# as in docker-compose.yml. If any of them stops, the others are stopped and the container exits,
# so the host starts it again: a half-working container would look healthy and do nothing.
set -uo pipefail

celery -A app.workers.celery_app worker --beat \
    --schedule /tmp/celerybeat-schedule \
    --concurrency "${WORKER_CONCURRENCY:-1}" \
    --loglevel "${CELERY_LOG_LEVEL:-warning}" &

# Behind the host's proxy, uvicorn reads FORWARDED_ALLOW_IPS itself (set it only there).
uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers \
    --log-level "${UVICORN_LOG_LEVEL:-warning}" &

stop_all() { kill -TERM $(jobs -p) 2>/dev/null; }
trap stop_all TERM INT

wait -n
status=$?
stop_all
wait
exit "$status"
