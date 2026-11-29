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
- Dependencies have version ranges and container tags; independent vulnerability scanning, production pinning and patching remain outstanding. Do not claim a clean dependency audit.
- Test outcomes for this patch must be collected on the user's Docker environment. Manual Swagger, role workflows, fresh installation and live attack demonstration remain required.
