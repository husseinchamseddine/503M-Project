\set ON_ERROR_STOP on
BEGIN;
SELECT pg_advisory_xact_lock(503001);
SELECT NOT EXISTS (SELECT 1 FROM schema_migrations WHERE version='003_positive_coupon_discounts') AS apply_migration \gset
\if :apply_migration
-- Lock coupon writes while classifying historical rows and replacing the check.
LOCK TABLE coupons IN ACCESS EXCLUSIVE MODE;
DELETE FROM coupons c
WHERE (c.fixed_cents = 0 OR c.percentage = 0)
  AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.coupon_id = c.id)
  AND NOT EXISTS (SELECT 1 FROM coupon_redemptions r WHERE r.coupon_id = c.id);
ALTER TABLE coupons DROP CONSTRAINT ck_coupon_discount;
ALTER TABLE coupons ADD CONSTRAINT ck_coupon_discount CHECK (
    (discount_type = 'FIXED' AND fixed_cents IS NOT NULL AND fixed_cents > 0 AND percentage IS NULL)
    OR
    (discount_type = 'PERCENT' AND percentage IS NOT NULL AND percentage > 0
        AND percentage <= 100 AND fixed_cents IS NULL)
) NOT VALID;
-- If history requires preserving a legacy row, new inserts and updates still
-- enforce the check. The application also excludes legacy zeroes from redemption.
SELECT NOT EXISTS (SELECT 1 FROM coupons WHERE fixed_cents = 0 OR percentage = 0) AS validate_discount \gset
\if :validate_discount
ALTER TABLE coupons VALIDATE CONSTRAINT ck_coupon_discount;
\endif
INSERT INTO schema_migrations(version) VALUES ('003_positive_coupon_discounts');
\endif
COMMIT;
