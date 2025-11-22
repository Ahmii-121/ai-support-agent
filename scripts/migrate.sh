#!/usr/bin/env bash
# One-shot release task: migrate the schema and seed demo data + the help-doc
# index. Runs as its own compose service / CI step — never inside an API
# replica — so that scaling the API to N instances can't race N migrations.
set -euo pipefail

echo "⏳ Waiting for Postgres to accept connections…"
python -m scripts.wait_for_db

echo "📦 Applying database migrations…"
alembic upgrade head

echo "🌱 Seeding demo data and ingesting help docs…"
python -m scripts.seed

echo "✅ Migrate + seed complete."
