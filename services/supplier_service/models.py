from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, Index, Integer, Numeric, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Flight(Base):
    """One dated flight instance with its own seat inventory. Times are naive UTC."""

    __tablename__ = "flights"
    __table_args__ = (Index("ix_flights_route_date", "origin", "destination", "depart_local_date"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    flight_no: Mapped[str] = mapped_column(String(12))
    airline: Mapped[str] = mapped_column(String(40))
    origin: Mapped[str] = mapped_column(String(3))
    destination: Mapped[str] = mapped_column(String(3))
    origin_tz: Mapped[str] = mapped_column(String(40))
    destination_tz: Mapped[str] = mapped_column(String(40))
    depart_at: Mapped[datetime] = mapped_column(DateTime)
    arrive_at: Mapped[datetime] = mapped_column(DateTime)
    depart_local_date: Mapped[date] = mapped_column(Date)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    seats_total: Mapped[int] = mapped_column(Integer)
    seats_available: Mapped[int] = mapped_column(Integer)
    international: Mapped[bool] = mapped_column(Boolean)


class Hotel(Base):
    __tablename__ = "hotels"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    city: Mapped[str] = mapped_column(String(3), index=True)
    city_name: Mapped[str] = mapped_column(String(40))
    country: Mapped[str] = mapped_column(String(2))
    timezone: Mapped[str] = mapped_column(String(40))
    stars: Mapped[int] = mapped_column(Integer)
    price_per_night: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    rooms_total: Mapped[int] = mapped_column(Integer)
    rooms_available: Mapped[int] = mapped_column(Integer)
    international: Mapped[bool] = mapped_column(Boolean)
