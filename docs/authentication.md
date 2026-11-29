# Authentication and authorization milestone

Run `bash scripts/migrate.sh`, `docker compose up --build -d`, `bash scripts/test-auth.sh`, then `docker compose exec marketplace flask --app app:create_app seed-accounts` (or use `--app app` if preferred). The seed command prints random demo credentials only on initial creation; keep them privately for now. It does not seed products or coupons yet. The final README should describe reproducible demo credentials separately from deployment secrets.

## API contract (all bodies JSON)

| Method | Path | Body | Access |
|---|---|---|---|
| POST | /api/auth/register | full_name, email, phone, password | Anonymous |
| POST | /api/auth/login | email, password | Anonymous |
| GET | /api/auth/me | none | Authenticated after required admin rotation |
| POST | /api/auth/logout | {} | Authenticated |
| POST | /api/auth/password | current_password, new_password | Authenticated |
| POST | /api/admin/credentials | current_password, new_email, new_password | Admin initial rotation |
| POST | /api/seller/apply | store_name | Buyer |
| POST | /api/admin/sellers/{user_id}/verify | {} | Admin |
| POST | /api/admin/users/{user_id}/suspend | {} | Admin |
| POST | /api/admin/users/{user_id}/reactivate | {} | Admin |

Login returns a user summary and csrf_token; the opaque session cookie is set automatically. Authenticated state-changing calls require `X-CSRF-Token` with that token. Password changes and initial admin rotation return a replacement token and cookie; clients must use them. Sessions expire after 8 hours, and logout/suspension/password changes revoke the relevant sessions. Re-activation does not revive revoked tokens. Passwords use Werkzeug's scrypt hashing. Login limits are database-backed fixed windows (8/account/minute, 30/IP/minute); the local proxy can cause all proxied users to share an IP limit. Do not blindly trust forwarded IPs. Register is also IP-limited. Coupon and checkout limits will be attached when those endpoints exist.

`permissions.json` holds the RBAC matrix and ABAC assignments. `@protected` marks a route with its action; the global before_request hook denies unmarked routes, checks role and policy and logs decisions. Conditional routes must supply a trusted resource loader (or explicitly add a two-stage authorization design for complex checkout); never trust ownership or verification from the request. Future writes must re-check mutable attributes under database locks to avoid TOCTOU. Unit tests cover policy decisions; disposable PostgreSQL integration tests exercise account lifecycle. Health is a public liveness exception, not a privileged operation.

Local Docker is HTTP, so the cookie Secure flag is false in development only. For deployment use validated HTTPS, set COOKIE_SECURE=true and consider a __Host- cookie name. HttpOnly, SameSite=Strict, no Domain and Path=/ are set. CSRF tokens are bound to the opaque session and secret key; do not enable arbitrary CORS. JSON-only anonymous mutations prevent ordinary cross-origin form submissions. Authorization, login and admin events are JSON container logs (no passwords, session tokens, CSRF tokens). The existing audit_events table is reserved for future persistent audit use. OpenAPI, frontend pages, payment and order audit events, and production hardening remain future work.
