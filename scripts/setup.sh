#!/usr/bin/env bash
# Local demonstration startup; existing secrets and databases are preserved.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
command -v openssl >/dev/null || { echo 'openssl is required' >&2; exit 1; }
docker compose version >/dev/null
docker info >/dev/null
if [ ! -e .env ]; then
  (set -o noclobber; cat > .env <<EOF
MARKETPLACE_DB_PASSWORD=$(openssl rand -hex 32)
GATEWAY_DB_PASSWORD=$(openssl rand -hex 32)
MARKETPLACE_SECRET_KEY=$(openssl rand -hex 32)
GATEWAY_SECRET_KEY=$(openssl rand -hex 32)
PAYMENT_SIGNING_KEY=$(openssl rand -hex 32)
MARKETPLACE_PORT=5000
FRONTEND_PORT=5173
COOKIE_SECURE=false
EOF
  )
fi
if grep -Eq '^[A-Z_]+=replace-' .env || ! grep -Eq '^PAYMENT_SIGNING_KEY=[a-fA-F0-9]{64}$' .env; then
  echo 'Configure .env with real local secrets and a 64-hex payment signing key first; existing file preserved.' >&2
  exit 1
fi
chmod 600 .env
docker compose config --quiet
docker compose up -d marketplace-db gateway-db
for service in marketplace gateway; do
  ready=0
  for attempt in $(seq 1 60); do
    if docker compose exec -T "$service-db" pg_isready -U "$service" -d "$service" >/dev/null 2>&1; then ready=1; break; fi
    sleep 1
  done
  [ "$ready" = 1 ] || { echo "$service database not ready" >&2; exit 1; }
done
bash scripts/migrate.sh
docker compose up --build -d
# Save seed credentials locally rather than logging them or committing them.
credentials=.local-demo-credentials.txt
touch "$credentials"
chmod 600 "$credentials"
docker compose exec -T marketplace flask --app app:create_app seed-accounts >> "$credentials"
docker compose exec -T marketplace flask --app app:create_app seed-products
docker compose exec -T marketplace flask --app app:create_app seed-coupons
for attempt in $(seq 1 30); do
  if docker compose exec -T frontend node -e 'fetch("http://marketplace:5000/api/health").then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))' >/dev/null 2>&1; then
    echo 'Marketplace is responding. Open the frontend and Swagger at the ports configured in .env.'
    echo "Demo account creation output is saved in $credentials (Git-ignored). Existing passwords are not reset."
    exit 0
  fi
  sleep 1
done
echo 'Marketplace did not become ready; inspect docker compose logs.' >&2
exit 1
