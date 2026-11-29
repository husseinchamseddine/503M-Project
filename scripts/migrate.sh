#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for service in marketplace gateway; do
  echo "Applying $service schema migrations..."
  for migration in services/"$service"/migrations/*.sql; do
    docker compose exec -T "$service-db" psql -X -v ON_ERROR_STOP=1 -U "$service" -d "$service" < "$migration"
  done
done
