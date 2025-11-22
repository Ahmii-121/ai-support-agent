#!/usr/bin/env bash
# API entrypoint: wait for the database, then start the server. Schema
# migrations and seeding are a SEPARATE one-shot task (scripts/migrate.sh, run
# by the `migrate` compose service / a CI step), so every API replica starts
# ready-to-serve without each one trying to migrate.
set -euo pipefail

echo "⏳ Waiting for Postgres to accept connections…"
python -m scripts.wait_for_db

echo "🚀 Starting application: $*"
exec "$@"
