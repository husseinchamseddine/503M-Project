#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for service in marketplace gateway; do
  echo "=== $service schema ==="
  docker compose exec -T "$service-db" psql -X -v ON_ERROR_STOP=1 -U "$service" -d "$service" -c '\dt' -c 'SELECT version, applied_at FROM schema_migrations;'
  docker compose exec -T "$service-db" psql -X -v ON_ERROR_STOP=1 -U "$service" -d "$service" < "services/$service/migrations/verify.sql.test"
done
