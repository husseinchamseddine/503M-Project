# Architecture — initial design

## Services and trust boundaries

- Browser (untrusted) → React/Vite → Flask Marketplace API.
- Flask Marketplace API → its PostgreSQL database.
- Flask Marketplace API → internal payment gateway service (separate trust boundary).
- Payment gateway → its own PostgreSQL database; it must **not** use the marketplace database.
- The gateway must not trust unauthenticated direct requests from a browser or an attacker on the Docker network.

## Core domain entities (to be designed)

`User`, `Role`, `Store`, `SellerApplication`, `Product`, `Order`, `OrderLine`, `Coupon`, `CouponRedemption`, `Payment`, `AuditEvent`, `Session`.

Gateway will need `Charge` and a durable idempotency record.

## High-risk design decisions to finalize before implementing checkout

1. A server-side stable checkout request representation, keyed by buyer and idempotency key.
2. How to reserve/serialize inventory and coupon usage while contacting an external payment service.
3. How to guarantee no duplicate charging if two requests use the same idempotency key concurrently.
4. How to reconcile gateway approval with marketplace DB state without pretending cross-service ACID exists.
5. Signing/authentication protocol, key separation, canonical bytes, replay protection, exact amount/currency checks.
6. Immediate session revocation after suspension.
7. Default-deny permissions and ABAC policy mapping at every request boundary.

**No implementation of these controls exists in this scaffold.**
