# Catalog and order API

All paths below are under `/api`. JSON mutations require `Content-Type: application/json` and the session's `X-CSRF-Token`. The authenticated session cookie is issued by `/api/auth/login` and the token is available from `/api/auth/me`.

| Method | Path | Access |
|---|---|---|
| GET | `/products?q=...&limit=50&offset=0` | Public, published only |
| GET | `/products/{id}` | Public, published only |
| GET | `/seller/products` | Seller, own products (including drafts) |
| GET | `/seller/products/{id}` | Seller, P1 |
| POST | `/seller/products` | Seller, P2 |
| PATCH | `/seller/products/{id}` | Seller, P1+P2 |
| DELETE | `/seller/products/{id}` | Seller, P1; body `{}`; refuses deletion if order history exists |
| GET | `/buyer/orders` | Buyer, own orders |
| GET | `/buyer/orders/{id}` | Buyer, P1+P4 |
| GET | `/seller/orders` | Seller, own orders |
| GET | `/seller/orders/{id}` | Seller, P1+P4 |
| POST | `/seller/orders/{id}/ship` | Seller, P1+P4; body `{"tracking_number":"TRACK-1"}` |
| POST | `/buyer/orders/{id}/deliver` | Buyer, P1+P4; body `{}` |

Creation accepts name, description, price_cents, stock, optional status (DRAFT by default). Patch accepts a nonempty subset. Owner and order state cannot be set through arbitrary fields. Product deletion is optional functionality; historical references prevent deletion and unpublishing is available instead. Prices are integer USD cents, with a chosen upper bound of 10^12 cents. Text search uses SQLAlchemy parameter binding and escaped wildcard matching. List endpoints are scoped to the authenticated owner; order rows are also evaluated by the central policy engine. Mutating operations lock the actor and then the product/order row, and reevaluate authorization against the locked data. Invalid state transitions are denied by P4 (403). Logs record committed transitions. Frontend must display product text as plain text (React default escaping).

No schema migration is needed. Run `docker compose up --build -d`, then `bash scripts/test-auth.sh` (now includes catalog/order tests). The order tests insert synthetic payment/order fixtures only in the disposable test database; no public API can create a paid order yet. Run `docker compose exec marketplace flask --app app:create_app seed-products` after seeding accounts. No real checkout or payment processing is implemented in this milestone.
