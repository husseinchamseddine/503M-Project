# EECE 503M — Secure Multi-Vendor Marketplace

**Status: marketplace, payment simulator, React interface and API documentation implemented; final system verification and security documentation remain.**

Course project following `Project_2026.pdf`. The aim is a secure Flask marketplace with Buyer/Seller UI, Admin/Finance APIs, an independent payment simulator, central RBAC+ABAC authorization, and security testing.

## Components

| Directory | Responsibility |
| --- | --- |
| `services/marketplace/` | Flask marketplace API and centralized authorization |
| `services/gateway/` | Independent Flask simulated payment service |
| `frontend/` | React + Vite Buyer and Seller interface |
| `docs/` | Architecture, threat model and requirements tracker |

Both services have independent PostgreSQL instances. The gateway is Docker-network-internal; it is not exposed to the host by default. Separate Docker networks isolate frontend, payment and each database link.

## Getting started (Docker Desktop required)

```sh
bash scripts/setup.sh
```

On a fresh checkout this generates independent local secrets, starts the databases, applies migrations, builds and starts the application, and seeds the demo data. New account passwords are written to `.local-demo-credentials.txt` (ignored by Git, mode 600). Existing `.env` values and database volumes are preserved; existing passwords are not reset. If using an existing database, retain its original database passwords. Do not run seeding on a production deployment. If demo identities were previously changed or suspended, inspect the seed command's error rather than deleting data.

Open:
- Frontend: http://localhost:5173
- Marketplace API health: http://localhost:5000/api/health
- Swagger UI: http://localhost:5000/api/docs

To stop:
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

## Work remaining

Complete the final threat model with traceability, browser acceptance tests, and live demonstration plan. See [`docs/requirements-checklist.md`](docs/requirements-checklist.md). A passing health check does not establish security compliance.

## Demo accounts and coupons

| Account | Role |
|---|---|
| `admin@example.test` | Initial Admin; rotate email and password on first login |
| `finance@example.test` | Finance Officer |
| `buyer@example.test` | Buyer |
| `verified@example.test` | Buyer and verified Seller |
| `unverified@example.test` | Buyer and unverified Seller |

`seed-accounts` prints randomly generated local passwords once at creation. Save them privately. It never resets existing accounts. Provide evaluator-specific demo credentials at submission through a secure handoff; never commit deployment passwords. The seed coupon codes are `WELCOME10`, `EXPIRED10`, and `LASTUSE10`. See [Swagger role workflow](docs/api/README.md).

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

## Git

This package includes an initialized local Git repository and its initial commit. Use a **new remote** only after reviewing what will be published:

```sh
git status
git log --oneline -1
# After you create an empty remote repository:
# git remote add origin <your-repository-URL>
# git push -u origin main
```

Do not push `.env`, credentials, real payment data, or private course materials. No remote is configured in the starter repository.
