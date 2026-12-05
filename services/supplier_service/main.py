"""Mock external supplier: flight/hotel inventory, live quotes and failure injection."""

import logging
import os
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import Depends, Header, Query
from fastapi.responses import Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from common.bugs import Bug, is_active
from common.clock import test_hooks_enabled
from common.db import make_engine, make_session_factory, startup_lock, wait_for_database
from common.errors import APIError
from common.web import create_app, require_token
from supplier_service import seed
from supplier_service.behaviour import (
    PRICE_CHANGE_FACTOR,
    Mode,
    Rule,
    failure_response,
    store,
)
from supplier_service.catalog import money
from supplier_service.models import Base, Flight, Hotel
from supplier_service.schemas import (
    BehaviourIn,
    BehaviourOut,
    FlightCreate,
    FlightOut,
    FlightSearchOut,
    HotelCreate,
    HotelOut,
    HotelSearchOut,
    InventoryOut,
    QuantityIn,
    QuoteOut,
    ReserveIn,
)

log = logging.getLogger("supplier")

# Set by docker-compose from SUPPLIER_WORKERS; behaviour rules need a single process.
WORKERS = int(os.environ.get("WORKERS", "1"))
engine = make_engine(os.environ.get("DATABASE_URL", "sqlite://"))
SessionFactory = make_session_factory(engine)


def _startup() -> None:
    wait_for_database(engine)
    with startup_lock(engine, "supplier-service-startup"):
        Base.metadata.create_all(engine)
        with SessionFactory() as session:
            if not session.scalar(select(func.count()).select_from(Flight)):
                seed.reset(session)


app = create_app(
    "supplier-service",
    "Supplier Service (mock)",
    "Mock airline/hotel supplier with live prices, inventory and failure injection.",
    startup=_startup,
)


def get_session() -> Iterator[Session]:
    with SessionFactory() as session:
        yield session


def api_key(x_api_key: str | None = Header(default=None)) -> None:
    require_token(x_api_key, os.getenv("SUPPLIER_API_KEY", ""), "X-Api-Key")


def hooks_only() -> None:
    if not test_hooks_enabled():
        raise APIError(404, "NOT_FOUND", "Test hooks are disabled")


Item = Flight | Hotel


def load_item(session: Session, item_id: str, *, for_update: bool = False) -> Item:
    model = Flight if item_id.startswith("FL-") else Hotel if item_id.startswith("HT-") else None
    item = None
    if model is not None:
        stmt = select(model).where(model.id == item_id)
        item = session.scalar(stmt.with_for_update() if for_update else stmt)
    if item is None:
        raise APIError(404, "ITEM_NOT_FOUND", f"No inventory item {item_id}")
    return item


def scope_of(item: Item) -> str:
    return f"{item.origin}-{item.destination}" if isinstance(item, Flight) else item.city


def units_of(item: Item) -> int:
    return item.seats_available if isinstance(item, Flight) else item.rooms_available


def item_out(item: Item, units: int | None = None) -> FlightOut | HotelOut:
    return FlightOut.of(item, units) if isinstance(item, Flight) else HotelOut.of(item, units)


# --------------------------------------------------------------------------- search


@app.get("/flights/search", response_model=FlightSearchOut, dependencies=[Depends(api_key)])
def search_flights(
    origin: str = Query(min_length=3, max_length=3),
    destination: str = Query(min_length=3, max_length=3),
    date_: date = Query(alias="date"),
    session: Session = Depends(get_session),
) -> FlightSearchOut | Response:
    origin, destination = origin.upper(), destination.upper()
    rule = store.resolve(f"{origin}-{destination}")
    if (short_circuit := failure_response(rule)) is not None:
        return short_circuit
    flights = session.scalars(
        select(Flight)
        .where(
            Flight.origin == origin,
            Flight.destination == destination,
            Flight.depart_local_date == date_,
        )
        .order_by(Flight.depart_at)
    ).all()
    sold_out = rule.mode == Mode.SOLD_OUT
    return FlightSearchOut(flights=[FlightOut.of(f, 0 if sold_out else None) for f in flights])


@app.get("/hotels/search", response_model=HotelSearchOut, dependencies=[Depends(api_key)])
def search_hotels(
    city: str = Query(min_length=3, max_length=3),
    session: Session = Depends(get_session),
) -> HotelSearchOut | Response:
    city = city.upper()
    rule = store.resolve(city)
    if (short_circuit := failure_response(rule)) is not None:
        return short_circuit
    hotels = session.scalars(select(Hotel).where(Hotel.city == city).order_by(Hotel.id)).all()
    sold_out = rule.mode == Mode.SOLD_OUT
    return HotelSearchOut(hotels=[HotelOut.of(h, 0 if sold_out else None) for h in hotels])


@app.get("/inventory/{item_id}", dependencies=[Depends(api_key)])
def get_item(item_id: str, session: Session = Depends(get_session)) -> FlightOut | HotelOut:
    return item_out(load_item(session, item_id))


# --------------------------------------------------------------------------- quote / reserve


@app.post("/inventory/{item_id}/quote", response_model=QuoteOut, dependencies=[Depends(api_key)])
def quote(
    item_id: str, body: QuantityIn, session: Session = Depends(get_session)
) -> QuoteOut | Response:
    item = load_item(session, item_id)
    rule = store.resolve(item.id, scope_of(item))
    if (short_circuit := failure_response(rule)) is not None:
        return short_circuit
    base = item.price if isinstance(item, Flight) else item.price_per_night
    unit_price = (
        money(base * Decimal(PRICE_CHANGE_FACTOR)) if rule.mode == Mode.PRICE_CHANGED else base
    )
    units = 0 if rule.mode == Mode.SOLD_OUT else units_of(item)
    return QuoteOut(
        item_id=item.id,
        kind="flight" if isinstance(item, Flight) else "hotel",
        unit_price=float(unit_price),
        available=units >= body.quantity,
        units_available=units,
        quoted_at=datetime.now(UTC),
        item=item_out(item, units),
    )


def _reserve_atomic(session: Session, item: Item, quantity: int) -> bool:
    """Single conditional UPDATE: the database arbitrates concurrent reservations."""
    if isinstance(item, Flight):
        stmt = (
            update(Flight)
            .where(Flight.id == item.id, Flight.seats_available >= quantity)
            .values(seats_available=Flight.seats_available - quantity)
        )
    else:
        stmt = (
            update(Hotel)
            .where(Hotel.id == item.id, Hotel.rooms_available >= quantity)
            .values(rooms_available=Hotel.rooms_available - quantity)
        )
    return session.execute(stmt).rowcount == 1


def _reserve_check_then_write(session: Session, item: Item, quantity: int) -> bool:
    """BUG-07: read, think, write back an absolute value. Concurrent callers all see the
    last seat as free and all succeed (lost update)."""
    available = units_of(item)
    if available < quantity:
        return False
    time.sleep(0.3)  # simulated pricing-engine round trip widens the race window
    if isinstance(item, Flight):
        item.seats_available = available - quantity
    else:
        item.rooms_available = available - quantity
    return True


@app.post(
    "/inventory/{item_id}/reserve", response_model=InventoryOut, dependencies=[Depends(api_key)]
)
def reserve(
    item_id: str, body: ReserveIn, session: Session = Depends(get_session)
) -> InventoryOut | Response:
    item = load_item(session, item_id)
    rule = store.resolve(item.id, scope_of(item))
    if (short_circuit := failure_response(rule)) is not None:
        return short_circuit
    if rule.mode == Mode.SOLD_OUT:
        raise APIError(409, "SOLD_OUT", f"{item_id} is sold out")
    if is_active(Bug.OVERSELL_RACE):
        ok = _reserve_check_then_write(session, item, body.quantity)
    else:
        ok = _reserve_atomic(session, item, body.quantity)
    if not ok:
        session.rollback()
        raise APIError(409, "SOLD_OUT", f"Not enough inventory left on {item_id}")
    session.commit()
    session.refresh(item)
    log.info("reserved %s x%s for %s", item_id, body.quantity, body.booking_ref)
    return InventoryOut(
        item_id=item.id,
        booking_ref=body.booking_ref,
        quantity=body.quantity,
        units_available=units_of(item),
    )


@app.post(
    "/inventory/{item_id}/release", response_model=InventoryOut, dependencies=[Depends(api_key)]
)
def release(item_id: str, body: ReserveIn, session: Session = Depends(get_session)) -> InventoryOut:
    item = load_item(session, item_id, for_update=True)
    if isinstance(item, Flight):
        item.seats_available = min(item.seats_total, item.seats_available + body.quantity)
    else:
        item.rooms_available = min(item.rooms_total, item.rooms_available + body.quantity)
    session.commit()
    return InventoryOut(
        item_id=item.id,
        booking_ref=body.booking_ref,
        quantity=body.quantity,
        units_available=units_of(item),
    )


# --------------------------------------------------------------------------- test support


@app.post(
    "/admin/flights",
    response_model=FlightOut,
    status_code=201,
    dependencies=[Depends(api_key), Depends(hooks_only)],
    tags=["test-support"],
)
def create_flight(body: FlightCreate, session: Session = Depends(get_session)) -> FlightOut:
    depart = body.depart_at if body.depart_at.tzinfo else body.depart_at.replace(tzinfo=UTC)
    depart = depart.astimezone(UTC)
    flight = Flight(
        id=f"FL-T{uuid.uuid4().hex[:10].upper()}",
        flight_no=body.flight_no,
        airline=body.airline,
        origin=body.origin.upper(),
        destination=body.destination.upper(),
        origin_tz=body.origin_tz,
        destination_tz=body.destination_tz,
        depart_at=depart.replace(tzinfo=None),
        arrive_at=(depart + timedelta(minutes=body.duration_minutes)).replace(tzinfo=None),
        depart_local_date=depart.astimezone(ZoneInfo(body.origin_tz)).date(),
        price=money(body.price),
        seats_total=body.seats,
        seats_available=body.seats,
        international=body.international,
    )
    session.add(flight)
    session.commit()
    return FlightOut.of(flight)


@app.post(
    "/admin/hotels",
    response_model=HotelOut,
    status_code=201,
    dependencies=[Depends(api_key), Depends(hooks_only)],
    tags=["test-support"],
)
def create_hotel(body: HotelCreate, session: Session = Depends(get_session)) -> HotelOut:
    hotel = Hotel(
        id=f"HT-T{uuid.uuid4().hex[:10].upper()}",
        name=body.name,
        city=body.city.upper(),
        city_name=body.city_name,
        country=body.country.upper(),
        timezone=body.timezone,
        stars=body.stars,
        price_per_night=money(body.price_per_night),
        rooms_total=body.rooms,
        rooms_available=body.rooms,
        international=body.country.upper() != "IN",
    )
    session.add(hotel)
    session.commit()
    return HotelOut.of(hotel)


@app.post(
    "/admin/reset", dependencies=[Depends(api_key), Depends(hooks_only)], tags=["test-support"]
)
def reset_inventory(session: Session = Depends(get_session)) -> dict[str, int]:
    store.clear()
    return seed.reset(session)


def _rules_out() -> BehaviourOut:
    return BehaviourOut(
        rules={
            target: {"mode": rule.mode.value, "delay_seconds": rule.delay_seconds}
            for target, rule in store.snapshot().items()
        }
    )


@app.get("/control/behaviour", response_model=BehaviourOut, dependencies=[Depends(api_key)])
def get_behaviour() -> BehaviourOut:
    return _rules_out()


@app.post(
    "/control/behaviour",
    response_model=BehaviourOut,
    dependencies=[Depends(api_key), Depends(hooks_only)],
    tags=["test-support"],
)
def set_behaviour(body: BehaviourIn) -> BehaviourOut:
    if WORKERS > 1 and body.mode != Mode.NORMAL:
        # Rules live in process memory: with several workers a rule would reach one process and
        # the next request could land on another. Refuse loudly instead of half-applying it.
        raise APIError(
            409,
            "BEHAVIOUR_NEEDS_ONE_WORKER",
            f"Failure injection needs SUPPLIER_WORKERS=1 (running {WORKERS} workers)",
        )
    store.set(body.target.upper(), Rule(body.mode, body.delay_seconds))
    log.info("behaviour %s -> %s", body.target, body.mode)
    return _rules_out()


@app.delete(
    "/control/behaviour",
    response_model=BehaviourOut,
    dependencies=[Depends(api_key), Depends(hooks_only)],
    tags=["test-support"],
)
def clear_behaviour(target: str | None = None) -> BehaviourOut:
    store.clear(target.upper() if target else None)
    return _rules_out()
