from datetime import datetime
from decimal import Decimal

from sqlalchemy import Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from common.db import PreciseDateTime


class Base(DeclarativeBase):
    pass


class Wallet(Base):
    __tablename__ = "wallets"

    agent_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    balance: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    updated_at: Mapped[datetime] = mapped_column(PreciseDateTime, server_default=func.now(6))


class LedgerEntry(Base):
    """Append-only ledger. (agent, type, reference) is unique, which makes debit and refund
    calls idempotent: a retried call returns the existing row instead of moving money again."""

    __tablename__ = "ledger_entries"
    __table_args__ = (UniqueConstraint("agent_id", "type", "reference", name="uq_ledger_ref"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agent_id: Mapped[str] = mapped_column(String(20), index=True)
    type: Mapped[str] = mapped_column(String(10))  # DEBIT | REFUND | TOPUP
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    balance_after: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    reference: Mapped[str] = mapped_column(String(80))
    booking_ref: Mapped[str | None] = mapped_column(String(40), index=True, nullable=True)
    description: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(PreciseDateTime, server_default=func.now(6))
