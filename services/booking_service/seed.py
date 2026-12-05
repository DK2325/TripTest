"""Reset agents and bookings: `python -m booking_service.seed`."""

from datetime import UTC, datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from booking_service.auth import hash_password
from booking_service.models import Agent, Booking, Passenger
from common.seed_agents import ALL_AGENTS, DEMO_PASSWORD


def reset(session: Session) -> dict[str, int]:
    session.execute(delete(Passenger))
    session.execute(delete(Booking))
    session.execute(delete(Agent))
    password_hash = hash_password(DEMO_PASSWORD)  # one hash is enough for seeded demo users
    now = datetime.now(UTC).replace(tzinfo=None)
    for agent in ALL_AGENTS:
        session.add(
            Agent(
                id=agent.id,
                email=agent.email,
                name=agent.name,
                agency_name=agent.agency,
                password_hash=password_hash,
                created_at=now,
            )
        )
    session.commit()
    return {"agents": len(ALL_AGENTS)}


if __name__ == "__main__":
    from booking_service.deps import SessionFactory, engine
    from booking_service.models import Base

    Base.metadata.create_all(engine)
    with SessionFactory() as s:
        print("booking seed:", reset(s))
