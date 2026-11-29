\set ON_ERROR_STOP on
BEGIN;
SELECT pg_advisory_xact_lock(503001);
SELECT NOT EXISTS (SELECT 1 FROM schema_migrations WHERE version='002_rate_limits') AS apply_migration \gset
\if :apply_migration
CREATE TABLE rate_limits (
    scope varchar(64) NOT NULL,
    key_hash varchar(64) NOT NULL,
    bucket bigint NOT NULL,
    hits bigint NOT NULL CHECK (hits > 0),
    PRIMARY KEY(scope,key_hash,bucket)
);
INSERT INTO schema_migrations(version) VALUES ('002_rate_limits');
\endif
COMMIT;
