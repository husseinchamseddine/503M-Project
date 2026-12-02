"""Marketplace schema. All money is represented in integer USD cents."""
from sqlalchemy import (BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey,
                        ForeignKeyConstraint, Index, Integer, Numeric, String, Text,
                        UniqueConstraint, Uuid, func, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    phone: Mapped[str] = mapped_column(String(40))
    password_hash: Mapped[str] = mapped_column(Text)
    account_type: Mapped[str] = mapped_column(String(16), server_default="BUYER")
    suspended: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    must_change_credentials: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        CheckConstraint("account_type IN ('BUYER','FINANCE','ADMIN')", name="ck_user_type"),
        CheckConstraint("email = lower(btrim(email)) AND length(email) > 0", name="ck_user_email_normalized"),
        UniqueConstraint("id", "account_type", name="uq_user_id_type"),
    )


class Session(Base):
    __tablename__ = "sessions"
    # Store a digest of a cryptographically random opaque token, not the token itself.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    expires_at = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (CheckConstraint("expires_at > created_at", name="ck_session_expiry"),)


class SellerProfile(Base):
    __tablename__ = "seller_profiles"
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    account_type: Mapped[str] = mapped_column(String(16), server_default="BUYER")
    store_name: Mapped[str] = mapped_column(String(160))
    verification_status: Mapped[str] = mapped_column(String(12), server_default="UNVERIFIED")
    __table_args__ = (
        CheckConstraint("account_type = 'BUYER'", name="ck_seller_buyer_only"),
        CheckConstraint("verification_status IN ('UNVERIFIED','VERIFIED')", name="ck_seller_status"),
        ForeignKeyConstraint(["user_id", "account_type"], ["users.id", "users.account_type"], name="fk_seller_buyer"),
    )


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("seller_profiles.user_id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    price_cents: Mapped[int] = mapped_column(BigInteger)
    stock: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), server_default="DRAFT")
    __table_args__ = (
        CheckConstraint("price_cents >= 0", name="ck_product_price"),
        CheckConstraint("stock >= 0", name="ck_product_stock"),
        CheckConstraint("status IN ('DRAFT','PUBLISHED')", name="ck_product_status"),
        UniqueConstraint("id", "seller_id", name="uq_product_seller"),
        Index("ix_product_status_name", "status", "name"),
    )


class Coupon(Base):
    __tablename__ = "coupons"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    discount_type: Mapped[str] = mapped_column(String(12))
    fixed_cents: Mapped[int | None] = mapped_column(BigInteger)
    percentage = mapped_column(Numeric(7, 4), nullable=True)
    valid_from = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until = mapped_column(DateTime(timezone=True), nullable=False)
    max_uses: Mapped[int] = mapped_column(Integer)
    used_count: Mapped[int] = mapped_column(Integer, server_default="0")
    created_by: Mapped[int] = mapped_column(BigInteger)
    creator_type: Mapped[str] = mapped_column(String(16), server_default="FINANCE")
    __table_args__ = (
        CheckConstraint("creator_type = 'FINANCE'", name="ck_coupon_finance_only"),
        ForeignKeyConstraint(["created_by", "creator_type"], ["users.id", "users.account_type"], name="fk_coupon_finance"),
        CheckConstraint("code = upper(btrim(code)) AND length(code) > 0", name="ck_coupon_code"),
        CheckConstraint("(discount_type = 'FIXED' AND fixed_cents IS NOT NULL AND fixed_cents > 0 AND percentage IS NULL) OR (discount_type = 'PERCENT' AND percentage IS NOT NULL AND percentage > 0 AND percentage <= 100 AND fixed_cents IS NULL)", name="ck_coupon_discount"),
        CheckConstraint("valid_until > valid_from", name="ck_coupon_dates"),
        CheckConstraint("max_uses > 0 AND used_count BETWEEN 0 AND max_uses", name="ck_coupon_usage"),
    )


class CheckoutRequest(Base):
    __tablename__ = "checkout_requests"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    buyer_id: Mapped[int] = mapped_column(BigInteger)
    buyer_type: Mapped[str] = mapped_column(String(16), server_default="BUYER")
    idempotency_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    gateway_key = mapped_column(Uuid, nullable=False, unique=True)
    created_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        CheckConstraint("buyer_type = 'BUYER'", name="ck_checkout_buyer"),
        ForeignKeyConstraint(["buyer_id", "buyer_type"], ["users.id", "users.account_type"], name="fk_checkout_buyer"),
        UniqueConstraint("buyer_id", "idempotency_key", name="uq_checkout_buyer_key"),
        UniqueConstraint("id", "buyer_id", name="uq_checkout_id_buyer"),
    )


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    checkout_request_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    buyer_id: Mapped[int] = mapped_column(BigInteger, index=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("seller_profiles.user_id"), index=True)
    coupon_id: Mapped[int | None] = mapped_column(ForeignKey("coupons.id"))
    shipping_address: Mapped[str] = mapped_column(Text)
    subtotal_cents: Mapped[int] = mapped_column(BigInteger)
    discount_cents: Mapped[int] = mapped_column(BigInteger)
    total_cents: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), server_default="USD")
    status: Mapped[str] = mapped_column(String(12))
    payment_outcome: Mapped[str] = mapped_column(String(12))
    tracking_number: Mapped[str | None] = mapped_column(String(128))
    created_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        ForeignKeyConstraint(["checkout_request_id", "buyer_id"], ["checkout_requests.id", "checkout_requests.buyer_id"], name="fk_order_checkout_buyer"),
        CheckConstraint("buyer_id <> seller_id", name="ck_order_no_self_dealing"),
        CheckConstraint("subtotal_cents >= 0 AND discount_cents BETWEEN 0 AND subtotal_cents AND total_cents = subtotal_cents - discount_cents", name="ck_order_totals"),
        CheckConstraint("coupon_id IS NOT NULL OR discount_cents = 0", name="ck_order_coupon_discount"),
        CheckConstraint("currency = 'USD'", name="ck_order_currency"),
        CheckConstraint("(status = 'FAILED' AND payment_outcome = 'DECLINED') OR (status IN ('PAID','SHIPPED','DELIVERED') AND payment_outcome = 'APPROVED')", name="ck_order_outcome"),
        CheckConstraint("(status IN ('SHIPPED','DELIVERED') AND tracking_number IS NOT NULL AND length(btrim(tracking_number)) > 0) OR (status IN ('PAID','FAILED') AND tracking_number IS NULL)", name="ck_order_tracking"),
        UniqueConstraint("id", "seller_id", name="uq_order_seller"),
        UniqueConstraint("id", "buyer_id", "coupon_id", "payment_outcome", name="uq_order_redemption"),
        UniqueConstraint("id", "total_cents", "currency", "payment_outcome", name="uq_order_payment"),
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    order_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    product_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    seller_id: Mapped[int] = mapped_column(BigInteger)
    product_name: Mapped[str] = mapped_column(String(200))
    unit_price_cents: Mapped[int] = mapped_column(BigInteger)
    quantity: Mapped[int] = mapped_column(Integer)
    __table_args__ = (
        ForeignKeyConstraint(["order_id", "seller_id"], ["orders.id", "orders.seller_id"], name="fk_item_order_seller"),
        ForeignKeyConstraint(["product_id", "seller_id"], ["products.id", "products.seller_id"], name="fk_item_product_seller"),
        CheckConstraint("quantity > 0 AND unit_price_cents >= 0", name="ck_item_values"),
    )


class Payment(Base):
    __tablename__ = "payments"
    order_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    charge_id = mapped_column(Uuid, nullable=False, unique=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    outcome: Mapped[str] = mapped_column(String(12))
    verified_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        ForeignKeyConstraint(["order_id", "amount_cents", "currency", "outcome"], ["orders.id", "orders.total_cents", "orders.currency", "orders.payment_outcome"], name="fk_payment_matches_order"),
    )


class CouponRedemption(Base):
    __tablename__ = "coupon_redemptions"
    coupon_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    buyer_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    order_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    payment_outcome: Mapped[str] = mapped_column(String(12), server_default="APPROVED")
    redeemed_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        CheckConstraint("payment_outcome = 'APPROVED'", name="ck_redemption_approved"),
        ForeignKeyConstraint(["order_id", "buyer_id", "coupon_id", "payment_outcome"], ["orders.id", "orders.buyer_id", "orders.coupon_id", "orders.payment_outcome"], name="fk_redemption_matches_order"),
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(120))
    decision: Mapped[str | None] = mapped_column(String(16))
    policy: Mapped[str | None] = mapped_column(String(120))
    resource_ref: Mapped[str | None] = mapped_column(String(160))
    request_id: Mapped[str | None] = mapped_column(String(128))
    created_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
