# Database design — initial schema

This is a design and migration milestone, not a completed security implementation.
The source of truth for application mappings is each service's `app/models.py`;
`migrations/001_initial.sql` is the corresponding immutable PostgreSQL migration.
Future schema changes must add a new migration rather than edit one already applied.

## Marketplace database

| Table | Purpose / relationships |
|---|---|
| users | One identity; account type BUYER, FINANCE or ADMIN; password hash, suspended, must-change-credentials flag |
| sessions | Many per user; hash of opaque random session token, expiry, revocation |
| seller_profiles | Zero or one per BUYER account; store name, verification status; existence grants Seller role in addition to Buyer |
| products | Many per seller profile; price cents, stock, Draft/Published |
| coupons | Many per finance account; normalized unique code, fixed cents or decimal percentage, validity and usage cap |
| checkout_requests | Many per Buyer; unique buyer/client key, normalized request digest, globally unique server gateway key |
| orders | At most one per checkout request; one seller, optional coupon, immutable price snapshot totals, shipping address, outcome and state |
| order_items | Many per order; one line per product, snapshot of name and unit price, positive quantity; composite foreign keys enforce same seller |
| payments | At most one per order; unique external gateway charge ID; composite FK matches order amount, currency and outcome |
| coupon_redemptions | At most one per buyer/coupon and order; must match an approved order with the same buyer and coupon |
| audit_events | Security event, optional actor, action, decision/policy, resource and correlation identifiers; no raw credentials |

## Gateway database

`charges` has its own unique UUID charge ID, unique server-generated idempotency key,
request digest, test card label, amount cents, USD currency, outcome, and creation time.
There is no cross-database FK. The marketplace validates the gateway's authenticated
response against its own expected key, amount, currency and status before persisting it.
Each database also has a `schema_migrations` bookkeeping table.

## Role representation

The fixed account types are mutually exclusive. A BUYER with a seller profile has both
Buyer and Seller roles; Finance and Admin cannot have seller profiles or Buyer checkout
records. Coupon creators must be Finance accounts. This replaces separate role membership
tables. The RBAC action matrix and ABAC mapping will be independently configurable in the
central policy module. Account creation and role changes must not accept client-controlled
privileged fields. Admin seeding must set `must_change_credentials=true` and the app must
block other actions until both default credentials are replaced.

## Enforcement boundary

Database checks provide defense in depth, but are not authorization. The application must
still enforce P1–P4 on all requests, seller verification and Published-only purchase,
suspended accounts and session invalidation, actual password hashing, coupon expiry,
server-side pricing and rounding (Decimal ROUND_HALF_UP), and valid order transitions.
An order's payment outcome must agree with its state; the schema does not prove a valid
signature was verified or force a payment row to exist. The checkout service must insert
order, items, payment and approved-only stock/redemption updates atomically. A failed
payment creates a Failed order/payment record without stock or redemption changes.
The coupon counter and redemption rows must be updated in the same transaction.
No raw tokens, password values, secrets or unnecessary personal data in audit logs.

## Planned checkout concurrency protocol

Use a PostgreSQL transaction, serialize requests for the same buyer/idempotency key,
and lock affected product rows in ascending ID order and the coupon row before
revalidating stock and coupon availability. Normalize duplicate product lines or reject
them, validate all input, and calculate prices under these locks. Call the gateway with a
stable server-side key and verify its signed response. Persist order and payment, and
modify stock/coupon usage only on verified approval. Commit before returning success.
Repeated identical keys must return the stored result; changed request digest is a conflict.
The gateway itself must atomically enforce its idempotency key and reject mismatched retries.

A local transaction cannot roll back an already committed external charge. Network failures
are explicitly outside course scope, but a database/process failure after gateway approval
remains a cross-service consistency risk. Before implementing checkout, design durable
attempt/recovery and reconciliation (including a stable gateway key and a frozen request)
if such failures are to be supported. Do not claim distributed atomicity from these tables.
The schema stores an internal request record, not a Pending order state.

## Apply and verify

From the root, with the existing Docker databases up:

```sh
bash scripts/migrate.sh
bash scripts/verify-schema.sh
docker compose up --build -d
```

The migration is transactional per database and skips versions already recorded. It does
not delete data. The verification script performs positive and negative constraint probes
inside rolled-back transactions; PostgreSQL sequences may advance. It does not prove
application security, signature validation, workflow enforcement, or concurrency behavior.
Schema constraints require actual PostgreSQL; SQLite is not a substitute for these tests.

Migration `003_positive_coupon_discounts` removes zero-value coupons with no orders
or redemptions and requires positive discount values on new writes. Referenced
legacy zero-value coupons are retained, excluded from further use, and keep the
new check in PostgreSQL's `NOT VALID` state until all rows satisfy it. The check
still applies to new inserts and updates. The percentage remains `NUMERIC(7,4)`.
