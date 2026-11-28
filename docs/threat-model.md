# Threat model — to complete

The course requires a **threat model with traceability**. This is a template, not a finished assessment.

## Scope and assumptions
- Marketplace, independent payment gateway, browsers, both databases, staff-facing APIs.
- Only simulated card labels; no real card processing.
- Payment gateway network timeouts are out of scope per assignment.

## Data-flow diagram
TODO: create level-1 DFD. Identify processes, stores, actors, flows, and trust boundaries with stable IDs.

## Assets
- Money/payment amount integrity
- Stock correctness
- Coupon use counters and eligibility
- User identities, session integrity, seller ownership
- Order-state correctness
- Audit evidence

## Threat register (template)

| Threat ID | Flow / asset | Abuse case | Severity | Mitigation | Test ID |
| --- | --- | --- | --- | --- | --- |
| T01 | Browser → checkout | Client changes product price or total | High | Server recalculation | TODO |
| T02 | Checkout → stock | Two buyers buy the final unit | High | Transaction/concurrency control | TODO |
| T03 | Gateway → marketplace | Forged payment approval | High | Verify response signature, amount/currency | TODO |
| T04 | Order APIs | Buyer reads another buyer's order | High | ABAC P1 ownership | TODO |
| T05 | Coupon usage | Last-use coupon redeemed twice | High | Atomic cap enforcement | TODO |
| T06 | Checkout → gateway | Idempotency replay double-charges | High | Durable idempotency + charge uniqueness | TODO |

Expand with STRIDE, role-specific misuse, risk decisions, and test evidence.
