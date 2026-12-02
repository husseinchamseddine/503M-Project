# Security review and hardening

Scope: reconstructed source from starter and six previously applied Git patches. This is a targeted review, not a penetration-test certificate. Prior local evidence: 32 marketplace, 3 gateway, 4 frontend tests and a real HTTP gateway smoke test passed before this change. Re-run them against this revision.

| Finding | Change | Verification |
| --- | --- | --- |
| CSRF checks previously ran after protected resource loaders (including cart locks and rate-limit consumption). | RBAC, JSON content type and CSRF now checked before any loader; final ABAC uses a single permission-matrix snapshot. | `test_csrf_before_cart_loader` |
| Malformed or non-ASCII token/signature headers could cause comparison errors. | Validate exact lowercase 64-hex format before constant-time comparison; opaque cookie shape validated. | `test_signature_header_format`, `test_unsigned_malformed_gateway_requests` |
| Ambiguous JSON (duplicate keys, non-finite numbers, invalid Unicode) was accepted by the default parser. | Both services use strict JSON parsing and return rejection instead of interpreting malformed input. | `test_strict_json`, gateway request tests |
| Misconfigured matrix types could be interpreted instead of rejected. | Validate role and policy lists; reject unknown names, extra keys and duplicate config keys. | `test_malformed_rule_fails_closed`, existing policy tests |
| All containers shared one network. | Separate frontend link, payment link, marketplace-data and gateway-data networks. Only marketplace connects to all relevant links; DB and gateway remain unexposed to host ports. | Compose review; run isolated smoke and manual Docker network checks |
| Sensitive API data had no universal cache policy. | `no-store` default, `nosniff`, frame denial and no-referrer headers; Swagger retains its own CSP. | `test_security_headers_and_unmapped_route` |
| Overlarge route IDs could reach PostgreSQL and cause numeric overflow. | Bound integer route parameters before resource loading. | `test_security_headers_and_unmapped_route` |
| Some invalid or throttled login attempts were not recorded as login failures. | Audit rejected login handler attempts, including rate-limit failures; central rejections still logged as authorization denials. | `test_login_limit_and_invalid_json`; inspect container logs |
| Gateway transport could honor environment proxies. | Disable urllib proxies and retain redirect rejection. | Source review and live E2E regression |
| Setup required multiple manual commands. | `bash scripts/setup.sh` initializes a fresh local deployment, preserves existing secrets and volumes, and writes newly generated demo credentials to an ignored local file. | Fresh isolated clone/startup test outstanding |

## Existing controls and residual risks

- Parameterized SQLAlchemy queries, strict allowed request fields, React text escaping, server-side sessions, rate limiting, P1–P4 ownership/state checks, integer money and HMAC verification remain in place. The new tests exercise SQL-like search text, ownership mass assignment, forged payment status, and password rotation. Browser XSS and CSRF checks remain part of manual acceptance; these tests are not a full fuzzing campaign.
- The system is a local simulated marketplace. HTTP is not encrypted; production requires TLS, secure cookies, hardened deployment and key management. Docker network segmentation is not a substitute for authentication.
- No real card data or real payment processor is used. Recovery after a crash between separate DB commits is not a distributed atomic transaction; production reconciliation is needed. Gateway timeout/network failures are outside the project brief.
- Fixed-window rate limits can allow bursts across window boundaries; source IP behind the frontend proxy is shared. No trusted forwarded-header configuration is assumed. Rate-limit rows and logs need production retention policies.
- The frontend has a lockfile and the Python images pin pip. Python application requirements still use ranges and container parents use tags. The dated dependency scans below apply to the tested images.
- The local verification results below cover the rebuilt images. A fresh production deployment and a full security assessment remain outside that coverage.

### Acceptance follow-up

Finance acceptance found that a 0% coupon could be created. Positive-only coupon
values are an additional business rule. The API and PostgreSQL now enforce that
rule while retaining Decimal percentage calculations and integer-cent totals.
Migration `003_positive_coupon_discounts` removes only unreferenced zero-value
coupons. Referenced legacy coupons are retained for historical records and
cannot be used again.

Authorization events record the target type and ID from range-checked route
parameters, with a stable rejection reason. Routes without a specific target
keep these fields null. Mixed-Seller cart rejection emits a dedicated
`cart_validation` event before checkout can create an order or contact the
gateway. Regression tests cover the coupon bounds, zero-total approval, audit
metadata, and the absence of business changes after a rejected cart.

Verification on December 3, 2026 (Beirut): migration 003 removed coupon #13
after confirming it had no orders or redemptions, and PostgreSQL validated the
new check. A disposable database verified preservation of a referenced legacy
zero coupon and its redemption, rejection of new zero coupons, and idempotent
migration reruns. The schema probes, payment integration smoke test, and
frontend build passed. Automated tests passed: 62 marketplace, 4 gateway,
and 4 frontend (70 total, up from the reported baseline of 56).
The rebuilt service produced both the P1 target-ID event and the mixed-Seller
checkout event during local checks. Authorization events without a specific
validated target keep the target fields null.

### Dependency and regression follow-up

The Marketplace and gateway Dockerfiles pin pip 26.2 before installing Python
requirements. This addresses the six advisories previously reported for pip
25.0.1. The frontend uses the version-3 lockfile generated by the previous image
and installs dependencies with `npm ci`.

The checkout and hardening suites now verify stock, coupon and duplicate-checkout
contention with a barrier and overlapping monotonic request windows. They also
check declined replay, buyer-scoped idempotency, strict checkout fields, missing
gateway signatures, single attachment of a charge identifier, and associated
denial events. Additional regressions check CSRF session binding, coupon and
checkout rate thresholds, and literal punctuation and markup in catalog data.

The concurrency tests use a PostgreSQL test database and simulated transport.
The separate real-gateway smoke test verifies real HTTP reconciliation and exact
replay with a disposable gateway. The demo headphone and coupon were reserved
throughout. Literal catalog text coverage does not establish browser XSS
resistance. The full signed-request mutation matrix, unexpected authenticated
gateway outcome, broader SQL-like input matrix, executable browser XSS, and
comprehensive per-variant payment audit verification remain outside the newly
executed coverage.

Verification on December 3, 2026 (Beirut) completed with 76 Marketplace,
4 gateway, and 4 frontend tests passing, for 84 total versus 70 previously.
The schema probes, disposable real-gateway smoke test, and frontend production
build passed. The four targeted checkout tests also passed in a separate run
that recorded overlapping request windows. The real-gateway run created two
charges, one approved and one declined. Exact replay added none.

Both Python images reported pip 26.2 and the installed package inventories
otherwise matched the prior scans. pip-audit reported no known vulnerabilities
in either installed Python inventory, and npm audit reported zero advisories
for the frontend lockfile. The read-only post-run snapshot matched the
prior inventory, coupon, account, order, and charge evidence byte-for-byte.

### Clean installation and submission review

On December 3, 2026 (Beirut), an archive of Git revision `5bec274` was
installed from an empty directory with `bash scripts/setup.sh`, a separate
Compose project, independent named database volumes, and alternate loopback
ports. The setup generated new secrets and five demo passwords in mode-0600
files. All five seeded accounts authenticated with the expected roles and
verification states. It initialized four products and three coupons, with no
orders or charges in the fresh demo databases. The public catalog showed only
the two Published products. Coupon previews accepted WELCOME10 and LASTUSE10
and rejected EXPIRED10 without consuming it. The frontend, frontend API
proxy, Marketplace API, Swagger page, Swagger bundle and OpenAPI document
responded with HTTP 200, and the internal gateway health check passed.

In the fresh Compose project, schema verification passed for both databases.
The suites passed **84 tests** (76 Marketplace, 4 gateway and 4 frontend).
The isolated real-gateway smoke test recorded exactly two charges, one
approved and one declined, with none added by replay. The frontend production
build succeeded. The existing demonstration snapshot matched the earlier
inventory, coupon, account, order and charge records. The final headphone
and the single use of LASTUSE10 remain available in that environment.

A targeted secret review covered the tracked tree and 132 reachable historical
blobs. No known local secret or high-signal credential pattern matched.
`.env` and `.local-demo-credentials.txt` are ignored. This review cannot rule
out every historical secret format or material beyond locally available refs.

Five security testing limitations remain:

1. The full signed-gateway-request mutation matrix was not executed.
2. An authenticated gateway response with an unexpected outcome was not
   independently exercised. Missing signatures and reused charge identifiers
   have regression coverage.
3. The broader SQL-like input matrix across login, product names, coupons and
   route IDs was not run. Existing search and literal-text cases passed.
4. Executable stored and reflected browser XSS checks were not run. Static
   rendering review and inert catalog-text tests are narrower evidence.
5. Audit verification is partial across all invalid gateway-response variants.
   Missing-signature and duplicate-charge denials were verified in isolated logs.

See the [threat model](threat-model.md) for control-to-test traceability and
the [requirements comparison](requirements-checklist.md) for the remaining
submission items. The older companion report can be submitted with updated
verification and an accurate contribution statement.
