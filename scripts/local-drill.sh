#!/usr/bin/env bash
# Disposable local rehearsal. Never reuse the application database or restore
# into an existing container. The Auth emulator must already be running.
set -euo pipefail
set -a
source .env.example
set +a
export PYTHONPATH=apps/api/src:apps/api/tests
id=$(docker run -d --rm -p 127.0.0.1::5432 -e POSTGRES_DB=margin \
  -e POSTGRES_PASSWORD=local_admin \
  -v "$PWD/infra/local.sql:/docker-entrypoint-initdb.d/roles.sql:ro" postgres:16-alpine)
trap 'docker stop "$id" >/dev/null' EXIT
export DRILL_CONTAINER="$id"
for delay in {1..60}; do
  if docker exec "$id" pg_isready -q -h 127.0.0.1 -U postgres; then break; fi
  sleep 1
done
docker exec -i "$id" psql -v ON_ERROR_STOP=1 -U postgres <<'SQL'
CREATE DATABASE phase3fresh OWNER margin_migrate;
CREATE DATABASE phase3restore OWNER margin_migrate;
CREATE DATABASE phase4after OWNER margin_migrate;
REVOKE CONNECT ON DATABASE phase3restore,phase4after FROM PUBLIC;
GRANT CONNECT ON DATABASE phase3restore,phase4after TO margin_migrate;
SQL
port=$(docker port "$id" 5432/tcp)
[[ $port =~ ^127\.0\.0\.1:[0-9]+$ ]]
export DATABASE_URL="${DATABASE_URL%:*}:${port##*:}/phase3fresh"
export MIGRATION_URL="${MIGRATION_URL%:*}:${port##*:}/phase3fresh"
export MAINTENANCE_URL="postgresql+psycopg://margin_maintenance:local_maintenance@$port/phase3fresh"
.venv/bin/alembic upgrade head
.venv/bin/alembic current --check-heads
.venv/bin/python scripts/drill.py
