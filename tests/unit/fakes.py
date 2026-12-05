"""In-memory fake of the booking repository.

A *fake* (working implementation, no I/O) rather than a mock: the logic under test reads back
what it wrote, so scripting every repository call with return values would test the script,
not the logic. Collaborators at the service boundary (supplier, wallet) are *mocks*, because
there we want to assert the exact calls made across the network.
"""

from booking_service.models import Booking
from booking_service.repository import DuplicateIdempotencyKey


class InMemoryBookingRepository:
    def __init__(self) -> None:
        self.rows: dict[str, Booking] = {}
        self.deleted: list[str] = []

    def find_by_idempotency_key(self, agent_id: str, key: str) -> Booking | None:
        return next(
            (b for b in self.rows.values() if b.agent_id == agent_id and b.idempotency_key == key),
            None,
        )

    def add_pending(self, booking: Booking) -> None:
        if booking.idempotency_key and self.find_by_idempotency_key(
            booking.agent_id, booking.idempotency_key
        ):
            raise DuplicateIdempotencyKey(booking.idempotency_key)
        self.rows[booking.id] = booking

    def save(self, booking: Booking) -> None:
        self.rows[booking.id] = booking

    def delete(self, booking: Booking) -> None:
        self.rows.pop(booking.id, None)
        self.deleted.append(booking.id)

    def get_for_agent(self, agent_id: str, booking_id: str) -> Booking | None:
        booking = self.rows.get(booking_id)
        return booking if booking and booking.agent_id == agent_id else None

    def get_any(self, booking_id: str) -> Booking | None:
        return self.rows.get(booking_id)

    def list_for_agent(
        self, agent_id: str, status: str | None, offset: int, limit: int
    ) -> tuple[list[Booking], int]:
        rows = [b for b in self.rows.values() if b.agent_id == agent_id]
        rows = [b for b in rows if status is None or b.status == status]
        return rows[offset : offset + limit], len(rows)
