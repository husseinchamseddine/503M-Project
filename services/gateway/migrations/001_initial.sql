-- Initial PostgreSQL schema; generated from app/models.py.
-- Apply via scripts/migrate.sh (safe to repeat on the same database).
\set ON_ERROR_STOP on
BEGIN;
SELECT pg_advisory_xact_lock(503001);
CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());
SELECT NOT EXISTS (SELECT 1 FROM schema_migrations WHERE version = '001_initial') AS apply_migration \gset
\if :apply_migration
CREATE TABLE charges (
	id UUID NOT NULL,
	idempotency_key UUID NOT NULL,
	request_hash VARCHAR(64) NOT NULL,
	card_label VARCHAR(20) NOT NULL,
	amount_cents BIGINT NOT NULL,
	currency VARCHAR(3) NOT NULL,
	outcome VARCHAR(12) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_charge_money CHECK (amount_cents >= 0 AND currency = 'USD'),
	CONSTRAINT ck_charge_result CHECK ((card_label = 'TEST-APPROVE' AND outcome = 'APPROVED') OR (card_label = 'TEST-DECLINE' AND outcome = 'DECLINED')),
	UNIQUE (idempotency_key)
);

INSERT INTO schema_migrations(version) VALUES ('001_initial');
\endif
COMMIT;
