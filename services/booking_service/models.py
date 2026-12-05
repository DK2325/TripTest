from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from common.db import PreciseDateTime


class Base(DeclarativeBase):
    pass


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    agency_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(PreciseDateTime)


class BookingStatus:
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class Booking(Base):
    """A flight or hotel booking. (agent_id, idempotency_key) is unique so concurrent retries
    of the same request cannot both create a booking."""

    __tablename__ = "bookings"
    __table_args__ = (
        UniqueConstraint("agent_id", "idempotency_key", name="uq_booking_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    agent_id: Mapped[str] = mapped_column(String(20), index=True)
    type: Mapped[str] = mapped_column(String(10))  # flight | hotel
    item_id: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(12), default=BookingStatus.PENDING)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    quantity: Mapped[int] = mapped_column(Integer)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    refund_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    travel_start: Mapped[datetime] = mapped_column(DateTime)  # naive UTC
    travel_end: Mapped[datetime] = mapped_column(DateTime)
    details: Mapped[dict[str, Any]] = mapped_column(JSON)
    idempotency_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(PreciseDateTime)
    updated_at: Mapped[datetime] = mapped_column(PreciseDateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(PreciseDateTime, nullable=True)
    modification_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    passengers: Mapped[list["Passenger"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan", lazy="selectin"
    )


class Passenger(Base):
    __tablename__ = "passengers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[str] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), index=True
    )
    pax_type: Mapped[str] = mapped_column(String(10))
    first_name: Mapped[str] = mapped_column(String(50))
    last_name: Mapped[str] = mapped_column(String(50))
    date_of_birth: Mapped[date] = mapped_column(Date)
    passport_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    nationality: Mapped[str] = mapped_column(String(2))

    booking: Mapped[Booking] = relationship(back_populates="passengers")
