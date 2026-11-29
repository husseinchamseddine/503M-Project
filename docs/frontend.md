# Marketplace frontend

React/Vite customer-facing storefront and seller workspace. Run through Docker Compose, open `http://localhost:5173`. Use this origin consistently (do not mix localhost and 127.0.0.1). Staff functions remain API-only.

## Design

White surfaces, slate/navy controls, soft blue-gray product illustrations, responsive layout. Product images are representative illustrations; the schema does not have photo URLs or uploads. No external asset/CDN or frontend library was added. The storefront supports server search, paging, details and shopping bag. The seller workspace supports draft/published product management and order fulfillment.

## Security boundaries

- Vite proxies `/api` to the marketplace service; the browser never calls the gateway. Same-origin requests send the HttpOnly session cookie. CSRF tokens live in memory and are attached to modifying requests. On refresh, `/auth/me` restores the session and CSRF token. The frontend does not store the session token or passwords.
- The UI restricts same-seller carts, own-product purchases and unauthorized actions for usability only. Backend RBAC/ABAC and input checks are authoritative. React renders plain text instead of raw HTML.
- Checkout sends only item IDs/quantities, shipping address, coupon code (optional), test card label and an idempotency key. Coupon preview comes from the backend. All displayed totals are estimates until an order is confirmed. No real card data is collected.
- Failed or uncertain checkout retains the original request/key in app memory for explicit retry. Do not refresh or abandon a request with an unknown outcome; check orders first. This is not durable client-side recovery across page refresh or logout. The backend remains responsible for idempotency and reconciliation.
- Local demo uses HTTP. Secure cookies/TLS must be configured for non-local deployment. Vite dev server is not a production deployment.

## Smoke test on the running stack

1. Open `http://localhost:5173`, confirm only published demo products appear, search and view details.
2. Register a new buyer or sign in with privately stored demo credentials. Add Demo Laptop, validate `WELCOME10`, choose `TEST-DECLINE`, submit. Confirm Failed order and unchanged stock/coupon use. Then use `TEST-APPROVE` and confirm Paid order. Test only synthetic shipping addresses.
3. Sign out; sign in as verified seller; see owned products and incoming Paid order. Ship using synthetic tracking number. Sign in as the buyer, confirm delivery. Check status Delivered.
4. Sign in as unverified seller, add a Draft and verify it stays out of public results. Publishing is disabled in UI and must also be denied by the backend.
5. Apply as seller from a fresh buyer account; verify through Admin API, refresh seller verification. Check password change, logout, and session revocation.
6. Run `docker compose exec -T frontend npm test` and `docker compose exec -T frontend npm run build`; rerun backend tests with `bash scripts/test-payments.sh`.

The smoke flow changes demo stock/coupon usage. Use the laptop rather than the last-stock headphones or last-use coupon if preserving those for a live attack demonstration. Avoid committing local `.env`, credentials or test addresses.
