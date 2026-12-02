# API reference and local interactive Swagger

- Marketplace: `http://localhost:5000/api/docs` (use the same hostname for the frontend, or a separate private browser window for another role).
- Machine-readable marketplace contract: `/api/openapi.json`.
- Checked-in contracts: `marketplace.openapi.yaml` and `gateway.openapi.yaml`. They use JSON serialization, which is valid YAML. The exact same contents live in the corresponding service's `app/openapi.json`; update both copies together.
- The gateway's API is intentionally internal. No new gateway port, public signing endpoint or credential exposure is introduced.

## Swagger role workflow

1. Open Swagger. Expand `POST /api/auth/login`, click **Try it out**, replace the email and password placeholders with a locally seeded account, and click **Execute**. A successful response sets the HttpOnly session cookie and includes a CSRF token. Swagger retains the CSRF token only in page memory; the browser sends the cookie automatically. Do not paste a session cookie into the Authorize dialog.
2. For a first-time Admin, execute `POST /api/admin/credentials` immediately, supplying the original password and a different email and password. The rotated session and CSRF token replace the old ones. Admin operations are blocked until rotation. The read-only Swagger documentation remains accessible so this operation can be performed.
3. Test Admin seller verification or suspension/reactivation with an actual user ID. Use the Finance account to create coupons and list payments. Admin is not authorized to list payments or create coupons. Finance cannot verify sellers or suspend accounts.
4. Execute `POST /api/auth/logout` with `{}` before switching roles. To use different identities simultaneously, use different browser profiles or a private window. Browsers share cookies across ports on the same hostname.
5. If automatic CSRF capture fails, use the `csrf_token` from the login/rotation response and enter it into the `csrfToken` field in Swagger's Authorize dialog. For an active ordinary session, `/api/auth/me` returns the token. If a first-time Admin reloads and loses the token before rotation, clear the local session cookie in the browser and sign in again. Do not publish screenshots containing passwords or CSRF tokens.

## Verification

`bash scripts/test-payments.sh` runs the existing tests plus route/spec coverage and Swagger asset checks. `bash scripts/test-e2e.sh` creates two new disposable databases and a temporary gateway container on the existing Docker network. The marketplace Flask test client uses the real gateway HTTP transport, a fresh test signing key, and synthetic users/products. It tests decline, approval, coupon accounting, exact replay, cross-user access and delivery, then independently checks that the gateway created exactly two charges. The normal demo databases remain untouched. This is not a browser automation test or a test of the normal running marketplace Gunicorn worker.

Swagger UI assets are pinned at build time and served locally; no public CDN, external validator or persistent Swagger authorization. The documentation is not a security boundary. Authorization is enforced by the same central policy as other marketplace endpoints. Local HTTP is for development only.

Finance coupon creation requires a positive integer number of cents for fixed
discounts, or a percentage greater than zero and at most 100. Percentage strings
allow up to four decimal places. A positive discount may reduce the final
checkout total to zero. The server caps discounts at the subtotal.
