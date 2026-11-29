# Checkout and payment integrity

- `POST /api/finance/coupons`: finance-only; code, discount_type (FIXED/PERCENT), fixed_cents or percentage (decimal string or integer), valid_from, valid_until (ISO 8601 with offset), max_uses.
- `POST /api/coupons/validate`: buyer-only, P3; items and coupon_code. Quote only, no reservation.
- `POST /api/checkout`: buyer-only, P3; items (product_id, quantity), shipping_address, card_label, idempotency_key, optional coupon_code. Returns 201 for new Paid/Failed order, 200 on replay, 409 on conflict.
- `GET /api/finance/payments`: finance only. Pagination as catalog.
- `POST /charge` (internal gateway): canonical JSON, HMAC request header and signed response envelope. HMAC domains `charge-request-v1` and `charge-response-v1` differ. A dedicated shared key is required; both services reject unusable keys for payment. No redirects, configured URL only. Response binds charge ID, gateway idempotency key, request hash, amount, currency and outcome.

## Transactions

Buyer row locks serialize duplicate checkout keys; lock products in ascending ID order then lock coupon. Recompute totals and eligibility under these locks. Gateway inserts charge under unique idempotency constraint, returning original result on identical replay and rejecting changed charge parameters. Marketplace writes order, line snapshots, payment, stock and redemption in one transaction. Declined orders retain payment history but never decrement stock or consume coupon. Repeat buyer key returns existing order even if stock or coupon has changed. Charge ID is unique in marketplace. No client-supplied totals or success flags.

## Scope and limitations

The course assumes the gateway responds. The marketplace transaction and the remote charge cannot commit atomically. Stable gateway keys avoid duplicate charging after marketplace rollback when the same charge parameters are retried, but a crash after approval before local commit can require reconciliation, especially if inventory or prices change. Production needs a durable payment intent, reconciliation/compensation, and TLS (including internal service transport). This demo uses local Docker HTTP and signed messages, not encryption. No real card details are collected. HMAC establishes integrity/authentication between two trusted services, not public-key nonrepudiation. Avoid resetting only one database; the stable gateway key assumes the two databases belong to the same installation.

Seed with `flask --app app:create_app seed-coupons`: WELCOME10, EXPIRED10, LASTUSE10. Test with `bash scripts/test-payments.sh` (disposable DBs). Marketplace tests mock the signed transport, gateway tests exercise real gateway Flask and PostgreSQL; separate end-to-end Docker test remains necessary.
