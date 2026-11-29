#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
name="test_auth_$(date +%s)_$$"
cleanup() { docker compose exec -T marketplace-db dropdb -U marketplace --if-exists "$name"; }
docker compose exec -T marketplace-db createdb -U marketplace "$name"
trap cleanup EXIT
for migration in services/marketplace/migrations/*.sql; do
  docker compose exec -T marketplace-db psql -X -v ON_ERROR_STOP=1 -U marketplace -d "$name" < "$migration"
done
docker compose exec -T -e TEST_DB_NAME="$name" marketplace sh -c 'export TEST_DATABASE_URL="${DATABASE_URL%/*}/$TEST_DB_NAME"; python -m pytest -q'
