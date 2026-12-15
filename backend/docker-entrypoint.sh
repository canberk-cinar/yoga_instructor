#!/bin/sh
# Applies migrations (unless YOGA_SKIP_MIGRATIONS=1), then starts the API with ONE worker.
# --proxy-headers: the real client address for rate limits comes from the reverse proxy in front.
set -eu
if [ "${YOGA_SKIP_MIGRATIONS:-0}" != "1" ]; then
  alembic upgrade head
fi
exec uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1 \
  --proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}"
