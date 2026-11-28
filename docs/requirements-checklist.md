# Course requirements — implementation tracker

All items are **not implemented** at initialization unless marked as infrastructure scaffold.

## Identity and roles
- [ ] Buyer registration with full name/email/phone/password
- [ ] Buyer to Seller application, Unverified until approved
- [ ] Seeded Finance Officer accounts
- [ ] Default Admin must change email and password before other actions
- [ ] Role separation: Admin/Finance Officer cannot be Buyer/Seller
- [ ] Suspended users cannot log in; existing sessions revoked immediately

## Products and orders
- [ ] Seller-owned products, Draft/Published statuses
- [ ] Public Published catalog and search; private Drafts
- [ ] Verified sellers only publish
- [ ] Single-seller checkout
- [ ] Shipped with tracking, Delivered confirmation
- [ ] State machine: Checkout→Paid/Failed; Paid→Shipped; Shipped→Delivered

## Gateway, checkout, coupons
- [ ] Gateway: Charge endpoint, `TEST-APPROVE`, `TEST-DECLINE`, charge ID
- [ ] Secure marketplace→gateway communications
- [ ] Server-side price, discount, total computation
- [ ] Positive integer quantities, stock checks, no negative money
- [ ] Integer cents/Decimal and half-up rounding
- [ ] Signed gateway response and amount/currency verification
- [ ] Idempotency key prevents double charge, unique charge ID
- [ ] Atomic stock/coupon behavior under concurrent requests
- [ ] Declined payment leaves stock/coupon unaffected
- [ ] Finance coupons: type, validity, global cap, per-buyer once, one per order, cap discount

## Authorization and hardening
- [ ] One central authorization module used by **every** route
- [ ] Configurable RBAC matrix and ABAC mapping
- [ ] Default deny, deny overrides, fail closed
- [ ] P1 ownership, P2 seller verification, P3 no self-dealing, P4 order state
- [ ] Automated allow and deny for every ABAC policy
- [ ] Rate limits login, coupon validation, checkout
- [ ] Log authentication, every allow/deny policy decision, orders/payment changes, Admin actions
- [ ] Review injection, XSS, CSRF, secure credential storage, key management

## Delivery
- [x] Repository and component folders initialized
- [x] Docker Compose scaffold for two services + two databases + frontend
- [ ] Fully working one-command boot verified on Docker
- [ ] Seed script with required sample accounts and coupons
- [ ] Buyer/Seller frontend; Admin/Finance API-only
- [ ] OpenAPI docs for **every** endpoint
- [ ] Complete security document, threat model and traceability
- [ ] README seeded passwords/test accounts; contribution statement
- [ ] End-to-end and adversarial demo testing
