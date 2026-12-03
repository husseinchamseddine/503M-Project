# EECE 503M — Secure Multi-Vendor Marketplace

Local simulated marketplace for the AUB EECE503M Software Security Project.
The Buyer and Seller interface uses React. Admin and Finance operations are
available through the Flask API and Swagger.

## Components

| Directory               | Responsibility                                      |
| ----------------------- | --------------------------------------------------- |
| `services/marketplace/` | Flask marketplace API and centralized authorization |
| `services/gateway/`     | Independent Flask simulated payment service         |
| `frontend/`             | React + Vite Buyer and Seller interface             |
| `docs/`                 | Architecture, threat model and requirements tracker |

Both services have independent PostgreSQL instances. The gateway is Docker-network-internal; it is not exposed to the host by default. Separate Docker networks isolate frontend, payment and each database link.

## Clean installation

Install Docker with Compose v2, start its engine, and make sure Bash and
OpenSSL are available. From the repository root, run:

```sh
bash scripts/setup.sh
```

On a fresh checkout this generates independent local secrets, starts the databases, applies migrations, builds and starts the application, and seeds the demo data. New account passwords are written to `.local-demo-credentials.txt` (ignored by Git, mode 600). Existing `.env` values and database volumes are preserved; existing passwords are not reset. If using an existing database, retain its original database passwords. Do not run seeding on a production deployment. If demo identities were previously changed or suspended, inspect the seed command's error rather than deleting data.

Use the default loopback URLs:

- Frontend: http://localhost:5173
- Marketplace API health: http://localhost:5000/api/health
- Swagger UI: http://localhost:5000/api/docs

For a second installation beside a running demo, use a separate checkout and
set a distinct Compose project name and free ports before running setup. Keep
these exports in the shell when running subsequent Compose or test commands.

```sh
export COMPOSE_PROJECT_NAME=eece503m-evaluator
export MARKETPLACE_PORT=15000 FRONTEND_PORT=15173
bash scripts/setup.sh
```

This example serves the frontend at http://localhost:15173 and Swagger at
http://localhost:15000/api/docs.

To stop the selected Compose project while retaining its named volumes:

```sh
docker compose down
```

To run the test suites and isolated cross-service smoke test:

```sh
bash scripts/verify-schema.sh
bash scripts/test-payments.sh
bash scripts/test-e2e.sh
docker compose exec -T frontend npm test
docker compose exec -T frontend npm run build
```

To see logs:

```sh
docker compose logs -f
```

> Never commit `.env`, `.local-demo-credentials.txt` or real keys. The `.env.example` values are placeholders for local development only. Database ports are not exposed publicly.

## Verification and submission

See the [course requirements comparison](docs/requirements-checklist.md) and
[security audit](docs/security-audit.md) for dated results, coverage and
submission items. Include the companion security document with the actual team
contribution statement.

## Demo accounts and coupons

| Account                   | Role                                                    |
| ------------------------- | ------------------------------------------------------- |
| `admin@example.test`      | Initial Admin; rotate email and password on first login |
| `finance@example.test`    | Finance Officer                                         |
| `buyer@example.test`      | Buyer                                                   |
| `verified@example.test`   | Buyer and verified Seller                               |
| `unverified@example.test` | Buyer and unverified Seller                             |

`seed-accounts` prints randomly generated local passwords once at creation. Save them privately. It never resets existing accounts. Provide evaluator-specific demo credentials at submission through a secure handoff; never commit deployment passwords. Open the generated credential file locally to retrieve the password for each
account. The Admin must replace both its email and password at first login.
See the [Swagger role workflow](docs/api/README.md).

| Coupon      | Fresh-seed behavior                                           |
| ----------- | ------------------------------------------------------------- |
| `WELCOME10` | Active 10% discount, up to 100 global uses and once per Buyer |
| `EXPIRED10` | Expired 10% coupon for rejection checks                       |
| `LASTUSE10` | Active 10% discount with one global use                       |

The catalog seeds a published laptop with five units, published headphones
with one unit, and two private Drafts. Use `TEST-APPROVE` and `TEST-DECLINE`
for simulated payments.

## Security and the course requirements

- Security logic must be enforced on the server (not just hidden in the frontend).
- Authentication must support immediate invalidation when accounts are suspended.
- RBAC + ABAC checks must be central, configurable, default-deny, deny-overrides, and fail-closed.
- No price, discount or total may be trusted from the browser.
- Payment gateway responses must be authenticated and checked against server-calculated amount/currency.
- Concurrent checkout and coupon redemptions need proven atomic behavior.
- Admin/Finance Officer interfaces may remain API-only.
- All endpoints need OpenAPI documentation.
- A threat model with traceability and security tests is required.
