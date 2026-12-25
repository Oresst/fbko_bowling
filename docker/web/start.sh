#!/bin/sh
set -eu

python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec python -m uvicorn config.asgi:application \
    --host 0.0.0.0 --port 8000 --workers 1 --lifespan off \
    --limit-concurrency 12 --timeout-keep-alive 5 \
    --no-access-log --no-server-header --no-proxy-headers
