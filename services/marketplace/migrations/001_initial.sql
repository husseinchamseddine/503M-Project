-- Initial PostgreSQL schema; generated from app/models.py.
-- Apply via scripts/migrate.sh (safe to repeat on the same database).
\set ON_ERROR_STOP on
BEGIN;
SELECT pg_advisory_xact_lock(503001);
CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());
SELECT NOT EXISTS (SELECT 1 FROM schema_migrations WHERE version = '001_initial') AS apply_migration \gset
\if :apply_migration
CREATE TABLE users (
	id BIGSERIAL NOT NULL,
	full_name VARCHAR(160) NOT NULL,
	email VARCHAR(254) NOT NULL,
	phone VARCHAR(40) NOT NULL,
	password_hash TEXT NOT NULL,
	account_type VARCHAR(16) DEFAULT 'BUYER' NOT NULL,
	suspended BOOLEAN DEFAULT false NOT NULL,
	must_change_credentials BOOLEAN DEFAULT false NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_user_type CHECK (account_type IN ('BUYER','FINANCE','ADMIN')),
	CONSTRAINT ck_user_email_normalized CHECK (email = lower(btrim(email)) AND length(email) > 0),
	CONSTRAINT uq_user_id_type UNIQUE (id, account_type),
	UNIQUE (email)
);

CREATE TABLE audit_events (
	id BIGSERIAL NOT NULL,
	actor_id BIGINT,
	event_type VARCHAR(80) NOT NULL,
	action VARCHAR(120) NOT NULL,
	decision VARCHAR(16),
	policy VARCHAR(120),
	resource_ref VARCHAR(160),
	request_id VARCHAR(128),
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE INDEX ix_audit_events_actor_id ON audit_events (actor_id);
CREATE TABLE checkout_requests (
	id BIGSERIAL NOT NULL,
	buyer_id BIGINT NOT NULL,
	buyer_type VARCHAR(16) DEFAULT 'BUYER' NOT NULL,
	idempotency_key VARCHAR(128) NOT NULL,
	request_hash VARCHAR(64) NOT NULL,
	gateway_key UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_checkout_buyer CHECK (buyer_type = 'BUYER'),
	CONSTRAINT fk_checkout_buyer FOREIGN KEY(buyer_id, buyer_type) REFERENCES users (id, account_type),
	CONSTRAINT uq_checkout_buyer_key UNIQUE (buyer_id, idempotency_key),
	CONSTRAINT uq_checkout_id_buyer UNIQUE (id, buyer_id),
	UNIQUE (gateway_key)
);

CREATE TABLE coupons (
	id BIGSERIAL NOT NULL,
	code VARCHAR(64) NOT NULL,
	discount_type VARCHAR(12) NOT NULL,
	fixed_cents BIGINT,
	percentage NUMERIC(7, 4),
	valid_from TIMESTAMP WITH TIME ZONE NOT NULL,
	valid_until TIMESTAMP WITH TIME ZONE NOT NULL,
	max_uses INTEGER NOT NULL,
	used_count INTEGER DEFAULT '0' NOT NULL,
	created_by BIGINT NOT NULL,
	creator_type VARCHAR(16) DEFAULT 'FINANCE' NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_coupon_finance_only CHECK (creator_type = 'FINANCE'),
	CONSTRAINT fk_coupon_finance FOREIGN KEY(created_by, creator_type) REFERENCES users (id, account_type),
	CONSTRAINT ck_coupon_code CHECK (code = upper(btrim(code)) AND length(code) > 0),
	CONSTRAINT ck_coupon_discount CHECK ((discount_type = 'FIXED' AND fixed_cents IS NOT NULL AND fixed_cents >= 0 AND percentage IS NULL) OR (discount_type = 'PERCENT' AND percentage IS NOT NULL AND percentage BETWEEN 0 AND 100 AND fixed_cents IS NULL)),
	CONSTRAINT ck_coupon_dates CHECK (valid_until > valid_from),
	CONSTRAINT ck_coupon_usage CHECK (max_uses > 0 AND used_count BETWEEN 0 AND max_uses),
	UNIQUE (code)
);

CREATE TABLE seller_profiles (
	user_id BIGINT NOT NULL,
	account_type VARCHAR(16) DEFAULT 'BUYER' NOT NULL,
	store_name VARCHAR(160) NOT NULL,
	verification_status VARCHAR(12) DEFAULT 'UNVERIFIED' NOT NULL,
	PRIMARY KEY (user_id),
	CONSTRAINT ck_seller_buyer_only CHECK (account_type = 'BUYER'),
	CONSTRAINT ck_seller_status CHECK (verification_status IN ('UNVERIFIED','VERIFIED')),
	CONSTRAINT fk_seller_buyer FOREIGN KEY(user_id, account_type) REFERENCES users (id, account_type)
);

CREATE TABLE sessions (
	token_hash VARCHAR(64) NOT NULL,
	user_id BIGINT NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	revoked_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (token_hash),
	CONSTRAINT ck_session_expiry CHECK (expires_at > created_at),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_sessions_user_id ON sessions (user_id);
CREATE TABLE orders (
	id BIGSERIAL NOT NULL,
	checkout_request_id BIGINT NOT NULL,
	buyer_id BIGINT NOT NULL,
	seller_id BIGINT NOT NULL,
	coupon_id BIGINT,
	shipping_address TEXT NOT NULL,
	subtotal_cents BIGINT NOT NULL,
	discount_cents BIGINT NOT NULL,
	total_cents BIGINT NOT NULL,
	currency VARCHAR(3) DEFAULT 'USD' NOT NULL,
	status VARCHAR(12) NOT NULL,
	payment_outcome VARCHAR(12) NOT NULL,
	tracking_number VARCHAR(128),
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_order_checkout_buyer FOREIGN KEY(checkout_request_id, buyer_id) REFERENCES checkout_requests (id, buyer_id),
	CONSTRAINT ck_order_no_self_dealing CHECK (buyer_id <> seller_id),
	CONSTRAINT ck_order_totals CHECK (subtotal_cents >= 0 AND discount_cents BETWEEN 0 AND subtotal_cents AND total_cents = subtotal_cents - discount_cents),
	CONSTRAINT ck_order_coupon_discount CHECK (coupon_id IS NOT NULL OR discount_cents = 0),
	CONSTRAINT ck_order_currency CHECK (currency = 'USD'),
	CONSTRAINT ck_order_outcome CHECK ((status = 'FAILED' AND payment_outcome = 'DECLINED') OR (status IN ('PAID','SHIPPED','DELIVERED') AND payment_outcome = 'APPROVED')),
	CONSTRAINT ck_order_tracking CHECK ((status IN ('SHIPPED','DELIVERED') AND tracking_number IS NOT NULL AND length(btrim(tracking_number)) > 0) OR (status IN ('PAID','FAILED') AND tracking_number IS NULL)),
	CONSTRAINT uq_order_seller UNIQUE (id, seller_id),
	CONSTRAINT uq_order_redemption UNIQUE (id, buyer_id, coupon_id, payment_outcome),
	CONSTRAINT uq_order_payment UNIQUE (id, total_cents, currency, payment_outcome),
	UNIQUE (checkout_request_id),
	FOREIGN KEY(seller_id) REFERENCES seller_profiles (user_id),
	FOREIGN KEY(coupon_id) REFERENCES coupons (id)
);

CREATE INDEX ix_orders_buyer_id ON orders (buyer_id);
CREATE INDEX ix_orders_seller_id ON orders (seller_id);
CREATE TABLE products (
	id BIGSERIAL NOT NULL,
	seller_id BIGINT NOT NULL,
	name VARCHAR(200) NOT NULL,
	description TEXT NOT NULL,
	price_cents BIGINT NOT NULL,
	stock INTEGER NOT NULL,
	status VARCHAR(12) DEFAULT 'DRAFT' NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_product_price CHECK (price_cents >= 0),
	CONSTRAINT ck_product_stock CHECK (stock >= 0),
	CONSTRAINT ck_product_status CHECK (status IN ('DRAFT','PUBLISHED')),
	CONSTRAINT uq_product_seller UNIQUE (id, seller_id),
	FOREIGN KEY(seller_id) REFERENCES seller_profiles (user_id)
);

CREATE INDEX ix_product_status_name ON products (status, name);
CREATE INDEX ix_products_seller_id ON products (seller_id);
CREATE TABLE coupon_redemptions (
	coupon_id BIGINT NOT NULL,
	buyer_id BIGINT NOT NULL,
	order_id BIGINT NOT NULL,
	payment_outcome VARCHAR(12) DEFAULT 'APPROVED' NOT NULL,
	redeemed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (coupon_id, buyer_id),
	CONSTRAINT ck_redemption_approved CHECK (payment_outcome = 'APPROVED'),
	CONSTRAINT fk_redemption_matches_order FOREIGN KEY(order_id, buyer_id, coupon_id, payment_outcome) REFERENCES orders (id, buyer_id, coupon_id, payment_outcome),
	UNIQUE (order_id)
);

CREATE TABLE order_items (
	order_id BIGINT NOT NULL,
	product_id BIGINT NOT NULL,
	seller_id BIGINT NOT NULL,
	product_name VARCHAR(200) NOT NULL,
	unit_price_cents BIGINT NOT NULL,
	quantity INTEGER NOT NULL,
	PRIMARY KEY (order_id, product_id),
	CONSTRAINT fk_item_order_seller FOREIGN KEY(order_id, seller_id) REFERENCES orders (id, seller_id),
	CONSTRAINT fk_item_product_seller FOREIGN KEY(product_id, seller_id) REFERENCES products (id, seller_id),
	CONSTRAINT ck_item_values CHECK (quantity > 0 AND unit_price_cents >= 0)
);

CREATE TABLE payments (
	order_id BIGINT NOT NULL,
	charge_id UUID NOT NULL,
	amount_cents BIGINT NOT NULL,
	currency VARCHAR(3) NOT NULL,
	outcome VARCHAR(12) NOT NULL,
	verified_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (order_id),
	CONSTRAINT fk_payment_matches_order FOREIGN KEY(order_id, amount_cents, currency, outcome) REFERENCES orders (id, total_cents, currency, payment_outcome),
	UNIQUE (charge_id)
);

INSERT INTO schema_migrations(version) VALUES ('001_initial');
\endif
COMMIT;
