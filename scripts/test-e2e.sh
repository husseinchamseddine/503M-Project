#!/usr/bin/env bash
# Real internal HTTP charge service, isolated temporary databases. No demo records touched.
set -euo pipefail
cd "$(dirname "$0")/.."
suffix="$(date +%s)_$$"
market="test_e2e_market_${suffix}"
gateway="test_e2e_gateway_${suffix}"
gw="test-e2e-gateway-${suffix//_/-}"
cleanup() {
  docker rm -f "$gw" >/dev/null 2>&1 || true
  docker compose exec -T marketplace-db dropdb -U marketplace --if-exists "$market" >/dev/null || true
  docker compose exec -T gateway-db dropdb -U gateway --if-exists "$gateway" >/dev/null || true
}
trap cleanup EXIT
# Use a test-only key; never print the deployment key.
key="$(openssl rand -hex 32)"
docker compose exec -T marketplace-db createdb -U marketplace "$market"
docker compose exec -T gateway-db createdb -U gateway "$gateway"
for migration in services/marketplace/migrations/*.sql; do
  docker compose exec -T marketplace-db psql -X -v ON_ERROR_STOP=1 -U marketplace -d "$market" < "$migration"
done
for migration in services/gateway/migrations/*.sql; do
  docker compose exec -T gateway-db psql -X -v ON_ERROR_STOP=1 -U gateway -d "$gateway" < "$migration"
done
docker compose run -d --no-deps --name "$gw" -e TEST_DB_NAME="$gateway" -e PAYMENT_SIGNING_KEY="$key" gateway sh -c 'export DATABASE_URL="${DATABASE_URL%/*}/$TEST_DB_NAME"; exec gunicorn --bind 0.0.0.0:5001 "app:create_app()"' >/dev/null
ready=0
for attempt in $(seq 1 20); do
  if docker compose exec -T marketplace python -c 'import sys,urllib.request; urllib.request.urlopen(sys.argv[1],timeout=2)' "http://$gw:5001/health" >/dev/null 2>&1; then ready=1; break; fi
  sleep 1
done
if [ "$ready" != 1 ]; then docker logs "$gw"; exit 1; fi
docker compose exec -T -e TEST_DB_NAME="$market" -e PAYMENT_GATEWAY_URL="http://$gw:5001" -e PAYMENT_SIGNING_KEY="$key" marketplace sh -c 'export TEST_DATABASE_URL="${DATABASE_URL%/*}/$TEST_DB_NAME"; PYTHONPATH=/app python tests/live_payment_smoke.py'
count="$(docker compose exec -T gateway-db psql -X -At -U gateway -d "$gateway" -c 'SELECT count(*) FROM charges')"
[ "$count" = 2 ] || { echo "Expected exactly two gateway charges, got $count" >&2; exit 1; }
echo 'PASS gateway database contains exactly two charges (declined + approved; replay created none).'
