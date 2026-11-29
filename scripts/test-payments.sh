#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/test-auth.sh
name="test_gateway_$(date +%s)_$$"
cleanup() { docker compose exec -T gateway-db dropdb -U gateway --if-exists "$name"; }
docker compose exec -T gateway-db createdb -U gateway "$name"
trap cleanup EXIT
for migration in services/gateway/migrations/*.sql; do
  docker compose exec -T gateway-db psql -X -v ON_ERROR_STOP=1 -U gateway -d "$name" < "$migration"
done
docker compose exec -T -e TEST_DB_NAME="$name" gateway sh -c 'export TEST_DATABASE_URL="${DATABASE_URL%/*}/$TEST_DB_NAME"; python -m pytest -q'
