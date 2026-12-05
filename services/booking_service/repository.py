"""Persistence boundary for bookings. The logic layer depends on the BookingRepository protocol,
so unit tests can swap in an in-memory fake (tests/unit/fakes.py)."""

from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from booking_service.models import Booking


class DuplicateIdempotencyKey(Exception):
    """Another request already claimed this (agent, idempotency key)."""


class BookingRepository(Protocol):
    def find_by_idempotency_key(self, agent_id: str, key: str) -> Booking | None: ...
    def add_pending(self, booking: Booking) -> None: ...
    def save(self, booking: Booking) -> None: ...
    def delete(self, booking: Booking) -> None: ...
    def get_for_agent(self, agent_id: str, booking_id: str) -> Booking | None: ...
    def get_any(self, booking_id: str) -> Booking | None: ...
    def list_for_agent(
        self, agent_id: str, status: str | None, offset: int, limit: int
    ) -> tuple[list[Booking], int]: ...


class SqlBookingRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def find_by_idempotency_key(self, agent_id: str, key: str) -> Booking | None:
        return self.session.scalar(
            select(Booking).where(Booking.agent_id == agent_id, Booking.idempotency_key == key)
        )

    def add_pending(self, booking: Booking) -> None:
        """Commit immediately so a concurrent retry sees the claimed key."""
        self.session.add(booking)
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise DuplicateIdempotencyKey(booking.idempotency_key) from exc

    def save(self, booking: Booking) -> None:
        self.session.add(booking)
        self.session.commit()

    def delete(self, booking: Booking) -> None:
        self.session.delete(booking)
        self.session.commit()

    def get_for_agent(self, agent_id: str, booking_id: str) -> Booking | None:
        return self.session.scalar(
            select(Booking).where(Booking.id == booking_id, Booking.agent_id == agent_id)
        )

    def get_any(self, booking_id: str) -> Booking | None:
        return self.session.get(Booking, booking_id)

    def list_for_agent(
        self, agent_id: str, status: str | None, offset: int, limit: int
    ) -> tuple[list[Booking], int]:
        filters = [Booking.agent_id == agent_id, Booking.status != "PENDING"]
        if status:
            filters.append(Booking.status == status)
        total = self.session.scalar(select(func.count()).select_from(Booking).where(*filters)) or 0
        rows = self.session.scalars(
            select(Booking)
            .where(*filters)
            .order_by(Booking.created_at.desc(), Booking.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return list(rows), total
