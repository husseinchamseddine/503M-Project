# EECE 503M — Secure Multi-Vendor Marketplace

**Status: initialized project scaffold, not a completed marketplace.**

Course project following `Project_2026.pdf`. The aim is a secure Flask marketplace with Buyer/Seller UI, Admin/Finance APIs, an independent payment simulator, central RBAC+ABAC authorization, and security testing.

## Components

| Directory | Responsibility |
| --- | --- |
| `services/marketplace/` | Flask marketplace API (currently health endpoint only) |
| `services/gateway/` | Independent Flask simulated payment service (currently health endpoint only) |
| `frontend/` | React + Vite shell (not yet user flows) |
| `docs/` | Architecture, threat model and requirements tracker |

Both services have independent PostgreSQL instances. The gateway is Docker-network-internal; it is not exposed to the host by default.

## Getting started (Docker Desktop required)

```sh
cp .env.example .env
# Edit .env and replace *every* placeholder with distinct local secrets/passwords.
docker compose up --build -d
```

Open:
- Frontend: http://127.0.0.1:5173
- Marketplace API health: http://127.0.0.1:5000/api/health

To stop:
```sh
docker compose down
```

To run the current scaffold smoke tests:
```sh
make test
```

To see logs:
```sh
docker compose logs -f
```

> Never commit `.env` or real keys. The `.env.example` values are placeholders for local development only. Database ports are not exposed publicly.

## Work remaining

No authentication, seller products, checkout, coupons, payment charge endpoint, audit logging, RBAC/ABAC policy engine, migrations, or real security checks have been implemented yet. See [`docs/requirements-checklist.md`](docs/requirements-checklist.md). A passing health smoke test does **not** demonstrate security compliance.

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
