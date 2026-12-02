# Marketplace threat model

The system is a local, simulated marketplace. Buyer, Seller, Finance Officer
and Admin requests reach the Flask Marketplace. Payment labels simulate a card
outcome. Each service has its own PostgreSQL database. Gateway timeouts and
network failure recovery are outside the course brief.

## Actors, stores, and trust boundaries

- **A1** Visitor or Buyer. **A2** Seller, who also has Buyer access.
  **A3** Finance Officer. **A4** Admin.
- **P1** React frontend and same-origin Vite proxy. **P2** Marketplace API
  and authorization policy. **P3** internal payment gateway.
- **D1** Marketplace PostgreSQL. **D2** gateway PostgreSQL.
  **D3** structured service logs. Local deployment secrets are read from
  environment configuration and are excluded from the frontend.

| Flow | From → To | Data and trust boundary |
| --- | --- | --- |
| F1 | A1–A4 → P1/P2 | Local HTTP session, catalog and account/business requests. The API treats request fields and IDs as untrusted. |
| F2 | P1 → P2 | Same-origin API proxy. The UI never supplies trusted identity, prices, or the payment outcome. |
| F3 | P2 ↔ D1 | Separate Marketplace data network. Stores identities, sessions, catalog, coupons, stock, orders, and payments. |
| F4 | P2 ↔ P3 | Internal payment network. Request and response HMACs bind transaction data and direction. |
| F5 | P3 ↔ D2 | Separate gateway data network. Stores charges and gateway idempotency keys. |
| F6 | P2/P3 → D3 | Decisions and state transitions with safe identifiers. Restrict log access and retention in deployment. |

## Threats, controls, and evidence

STRIDE codes are spoofing (S), tampering (T), repudiation (R), information
disclosure (I), denial of service (D), and elevation of privilege (E).

| Threat | Flow and asset | Control | Traceability |
| --- | --- | --- | --- |
| T01 (S, E) Credential and session misuse | F1, identities | Password hashing, opaque server-side sessions, Admin first-login rotation and revocation on suspension or password change | `test_account_lifecycle`, `test_password_rotation_revokes_copied_cookie`, prior Admin two-session suspension evidence |
| T02 (S, T) Cross-site state-change request | F1–F2, session integrity | Session-bound CSRF, Strict SameSite cookie, reject before cart loader | `test_csrf_before_cart_loader`, `test_csrf_is_bound_to_fixture_session` |
| T03 (I, E) Cross-account access, unverified publishing, self-dealing, or state bypass | F1–F3, ownership and order state | Central configured RBAC/ABAC, default deny, fail closed, P1–P4 | `test_policy`, `test_catalog_permissions`, `test_order_ownership_and_transitions`, `test_authorization_audit_identifies_target` |
| T04 (T) Price, total, or cart tampering | F2–F3, money and inventory | Strict fields, single-Seller cart, database price and stock, integer cents and Decimal rounding | `test_checkout_rules`, `test_checkout_rejects_fields_outside_client_contract`, `test_mixed_seller_cart_audit_and_no_business_changes` |
| T05 (T) Oversell or redeem the last coupon twice | F3, stock and coupon usage | Transactional checkout, row locks, usage limits, per-Buyer redemption uniqueness | `test_races`, with overlapping isolated test requests; real-gateway approval and decline smoke test |
| T06 (T, R) Duplicate checkout or charge | F3–F5, orders and payments | Buyer-scoped key, request fingerprint, unique charge per order, gateway idempotency | `test_concurrent_duplicate_checkout`, `test_declined_checkout_replay_preserves_state`, `test_checkout_key_is_scoped_to_buyer`, `test_payment_charge_identifier_cannot_be_attached_twice` |
| T07 (S, T) Invalid payment response used as approval | F4, payment outcome | Direction-specific HMAC, checked schema, amount, currency, key and request hash | `test_charge`, `test_payment_verification`, `test_unsigned_gateway_envelope_fails_closed_and_is_logged`, isolated gateway smoke test |
| T08 (T, I) SQL or browser injection | F1–F3, catalog, identity and sessions | SQLAlchemy parameter binding, strict input schemas, React text rendering | `test_injection_and_mass_assignment`, `test_catalog_preserves_literal_punctuation_and_markup`, frontend render-path source review. Executable browser XSS and the broader SQL-like input matrix remain open. |
| T09 (D) Credential or cart endpoint abuse | F1, service capacity | Login, coupon-preview and checkout rate limits | `test_login_limit_and_invalid_json`, `test_cart_rate_limit_precedes_business_changes` |
| T10 (R, I) Missing audit evidence or secret disclosure | F3–F6, accounts, payments and logs | Structured authorization and state events, safe resource identifiers, environment secrets and ignored credential files | Authorization and mixed-cart audit tests, prior Admin/Finance audit export, repository secret review. Per-variant payment audit coverage remains incomplete. |

## Residual risk and verification

Local HTTP has an eight-hour session lifetime and is limited to loopback.
Deployment requires TLS, Secure cookies, log retention and production key
management. Checkout has independent database commits across the Marketplace
and gateway, so a production deployment needs reconciliation. Tests use
disposable data and a simulated payment processor.

The [security audit](security-audit.md) records the latest test counts,
dependency checks and five remaining testing limitations. The [requirements
comparison](requirements-checklist.md) covers the handout and delivery items.
