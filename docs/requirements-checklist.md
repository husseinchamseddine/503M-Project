# Course requirements and submission traceability

Source: AUB EECE503M Software Security Project, `Project_2026.pdf`, pages 1–6.
The implementation and its evidence are listed below. Delivery items with open
questions appear separately.

| Brief | Requirement | Implementation and evidence |
| --- | --- | --- |
| pp. 1–2 | Buyer registration with name, email, phone, and password | Account routes and PostgreSQL authentication tests. Prior Buyer browser acceptance covered registration, duplicate email, weak password, and login. |
| pp. 1–2 | Buyer applies with a store name and retains Buyer access; Admin verifies Seller; Finance is seeded | Seed and account routes; clean-install account checks; prior Buyer/Seller/Admin acceptance. |
| pp. 1–2 | Initial Admin changes both email and password; suspend/reactivate accounts and immediately invalidate sessions | Account lifecycle and revocation tests; prior Admin acceptance tested both old sessions, replacement credentials, and reactivation. |
| pp. 1–2, 5 | Separation of duties and permission matrix | Configured roles restrict Finance coupon/payment operations and Admin verification/suspension. Buyer/Seller dual-role accounts retain both action sets. Account and policy tests plus prior role-separation evidence. |
| p. 2 | Product name, description, USD price, stock, Draft/Published; public browse and search; private non-purchasable Drafts | Marketplace product routes, React catalog and Seller workspace, schema checks, catalog regression tests, and prior Seller acceptance. |
| pp. 2–3 | Web checkout of product IDs/quantities, address, optional coupon and test label, with preview and single-Seller cart | React checkout, strict request schema, checkout tests, and prior Buyer and mixed-Seller checks. |
| pp. 2–3 | Separate Charge endpoint with amount, currency, test label, idempotency key and response charge ID; required test labels; immediate Paid/Failed | Gateway schema and tests plus real gateway integration. The gateway also provides an internal health endpoint for operational checks. |
| pp. 2–4 | Buyers and Sellers see their own orders; required tracking; Paid to Shipped to Delivered only; Failed is terminal | Order route and transition tests, isolated gateway smoke test, and prior Seller/Buyer fulfillment evidence. |
| p. 3 | Finance creates platform coupon code, percent/fixed amounts, dates, global cap, one use per Buyer; one coupon caps at subtotal | Coupon fixtures, isolated concurrency and zero-total tests, and prior Finance acceptance. |
| pp. 3–4 | Trusted server calculations; positive integer quantities; nonnegative amounts; cents/Decimal with half-up rounding | Checkout PostgreSQL tests and gateway smoke test. |
| pp. 3–4 | Stock and coupon mutate only on approval; overlapping stock and coupon contention yields one winner | Isolated PostgreSQL checkout tests with a barrier and recorded request overlap; decline and approval verified through the real test gateway. |
| p. 3 | Prevent duplicate charges; unique charge-to-order association; verify signature, amount and currency | Replay, duplicate checkout and charge reuse regressions; gateway tests; isolated real-gateway smoke test. |
| p. 4 | Rate-limit login, preview and checkout | Disposable PostgreSQL tests exercise all three thresholds. |
| pp. 4–5 | Central RBAC then ABAC using trusted attributes; database/session ownership and state; default deny, deny overrides and fail closed; configurable action/policy mapping | Marketplace authorization middleware and permission JSON; route coverage, policy, malformed configuration and PostgreSQL integration tests. |
| pp. 4–5 | P1 ownership, P2 verification, P3 self-purchase, P4 transitions; automated allow and deny for each | Policy matrix parametrizations and endpoint regressions exercise allowed and denied outcomes. |
| p. 3 | Record login successes/failures, authorization policies, payments, order transitions, and Admin actions | Structured container logs; archived acceptance excerpts and isolated payment audit events. Comprehensive per-variant payment audit verification remains a test limitation. |
| p. 5 | Flask and custom policy/checkout/coupon logic; Buyer/Seller UI and staff API; two services and two databases | Flask backends, React frontend, Compose networks and volumes, and clean setup evidence. |
| p. 5 | One-command startup and suitable seeds | `bash scripts/setup.sh` creates credentials, applies migrations and seeds all five accounts, four products, and three coupons on isolated volumes. |
| pp. 5–6 | OpenAPI documents every endpoint | Route/spec tests pass for both services. Swagger and the Marketplace OpenAPI document are served, and the internal gateway spec is supplied as a file. |
| p. 6 | Address course security topics and supply a threat model with traceability | Companion security report contains DFDs, STRIDE, threat/test traceability and residual risk. See also [security audit](security-audit.md) for newer verification evidence and the five remaining test limitations. |
| pp. 5–6 | List seed credentials, supply source and the security document, and identify each contributor | See open delivery items below. |

## Open delivery items and brief interpretations

- Add the actual team roster and individual contributions to the security
  document or provide instructor-approved alternative team arrangements.
  Repository history alone cannot establish those contributions or academic
  independence.
- The brief asks that seeded passwords appear in the README. This repository
  lists account names and generates unique passwords at launch in a private
  local file. Confirm evaluator acceptance of local generation or provide
  evaluator-specific credentials through an approved private handoff.
- Include the companion security report in the submission and reconcile its
  dated verification section with the current audit and readiness evidence.
  The report is separate from the Git repository.
- Public Marketplace documentation and liveness routes are intentional,
  read-only operational exceptions to the brief's literal visitor list.
  All still pass through the central role check. The initial Admin can log out
  and read public docs while business operations stay gated. The internal
  gateway has one business endpoint plus a liveness endpoint.
- The handout lists a 1 December submission deadline. This review does not
  establish whether submission took place or an extension applies.
