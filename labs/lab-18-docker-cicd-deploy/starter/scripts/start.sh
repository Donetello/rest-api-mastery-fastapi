#!/bin/sh
# The container's start command: bring the database up to date, then run the API.
set -e
alembic upgrade head
# --no-proxy-headers: nobody in front of us is trusted to say who the client is.
# Behind a proxy you trust, use --forwarded-allow-ips with its addresses (see deploy/README.md).
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers
