#!/usr/bin/env bash
set -euo pipefail

echo "⏳ Waiting for Postgres to accept connections…"
python -m scripts.wait_for_db

echo "📦 Applying database migrations…"
alembic upgrade head

echo "🌱 Seeding demo data and ingesting help docs…"
python -m scripts.seed

echo "🚀 Starting application: $*"
exec "$@"
