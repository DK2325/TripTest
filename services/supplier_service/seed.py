"""Reset supplier inventory: `python -m supplier_service.seed`."""

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import delete
from sqlalchemy.orm import Session

from supplier_service.catalog import seed_flights, seed_hotels
from supplier_service.models import Flight, Hotel


def reset(session: Session) -> dict[str, int]:
    today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    flights = seed_flights(today_ist)
    hotels = seed_hotels()
    session.execute(delete(Flight))
    session.execute(delete(Hotel))
    session.add_all(flights)
    session.add_all(hotels)
    session.commit()
    return {"flights": len(flights), "hotels": len(hotels)}


if __name__ == "__main__":
    from supplier_service.main import SessionFactory, engine
    from supplier_service.models import Base

    Base.metadata.create_all(engine)
    with SessionFactory() as s:
        print("supplier seed:", reset(s))
