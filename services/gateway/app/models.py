"""Independent payment gateway schema; no marketplace foreign keys."""
from sqlalchemy import BigInteger, CheckConstraint, DateTime, String, Uuid, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Charge(Base):
    __tablename__ = "charges"
    id = mapped_column(Uuid, primary_key=True)
    idempotency_key = mapped_column(Uuid, nullable=False, unique=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    card_label: Mapped[str] = mapped_column(String(20))
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    outcome: Mapped[str] = mapped_column(String(12))
    created_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        CheckConstraint("amount_cents >= 0 AND currency = 'USD'", name="ck_charge_money"),
        CheckConstraint("(card_label = 'TEST-APPROVE' AND outcome = 'APPROVED') OR (card_label = 'TEST-DECLINE' AND outcome = 'DECLINED')", name="ck_charge_result"),
    )
