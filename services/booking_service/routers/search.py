"""Flight and hotel search: validates the agent's query, asks the supplier, then filters,
sorts and paginates on our side (the supplier API has no pagination)."""

from datetime import date, datetime

from fastapi import APIRouter, Depends, Query

from booking_service import policy
from booking_service.auth import current_agent
from booking_service.clients import SupplierClient, SupplierFlight, SupplierHotel
from booking_service.deps import get_supplier
from booking_service.schemas import (
    FlightResult,
    FlightSearchPage,
    FlightSort,
    HotelResult,
    HotelSearchPage,
    HotelSort,
)
from booking_service.timeutils import agent_today, flight_local_times
from common.clock import request_now
from common.errors import validation_error

router = APIRouter(tags=["search"], dependencies=[Depends(current_agent)])

IATA = r"^[A-Za-z]{3}$"

FLIGHT_SORT_KEYS = {
    FlightSort.PRICE_ASC: (lambda f: (f.price, f.departure_utc), False),
    FlightSort.PRICE_DESC: (lambda f: (f.price, f.departure_utc), True),
    FlightSort.DEPARTURE: (lambda f: f.departure_utc, False),
    FlightSort.DURATION: (lambda f: (f.duration_minutes, f.price), False),
}
HOTEL_SORT_KEYS = {
    HotelSort.PRICE_ASC: (lambda h: (h.price_per_night, h.id), False),
    HotelSort.PRICE_DESC: (lambda h: (h.price_per_night, h.id), True),
    HotelSort.STARS_DESC: (lambda h: (h.stars, -h.price_per_night), True),
}


def to_flight_result(flight: SupplierFlight) -> FlightResult:
    times = flight_local_times(
        flight.depart_at, flight.arrive_at, flight.origin_tz, flight.destination_tz
    )
    return FlightResult(
        id=flight.id,
        flight_no=flight.flight_no,
        airline=flight.airline,
        origin=flight.origin,
        destination=flight.destination,
        departure_utc=flight.depart_at,
        arrival_utc=flight.arrive_at,
        departure_local=times.departure_local.isoformat(),
        arrival_local=times.arrival_local.isoformat(),
        arrival_day_offset=times.arrival_day_offset,
        duration_minutes=flight.duration_minutes,
        price=flight.price,
        currency=flight.currency,
        seats_available=flight.seats_available,
        international=flight.international,
    )


def bookable_flights(
    flights: list[SupplierFlight],
    seats: int,
    now: datetime,
    max_price: float | None,
    airline: str | None,
    sort: FlightSort,
) -> list[FlightResult]:
    chosen = [
        to_flight_result(f)
        for f in flights
        if f.seats_available >= seats
        and f.depart_at > now
        and (max_price is None or f.price <= max_price)
        and (not airline or f.airline.lower() == airline.lower())
    ]
    key, reverse = FLIGHT_SORT_KEYS[sort]
    return sorted(chosen, key=key, reverse=reverse)


@router.get("/flights/search", response_model=FlightSearchPage)
def search_flights(
    origin: str = Query(pattern=IATA),
    destination: str = Query(pattern=IATA),
    departure_date: date = Query(),
    return_date: date | None = None,
    adults: int = Query(default=1, ge=0, le=9),
    children: int = Query(default=0, ge=0, le=9),
    infants: int = Query(default=0, ge=0, le=9),
    sort: FlightSort = FlightSort.PRICE_ASC,
    max_price: float | None = Query(default=None, gt=0),
    airline: str | None = Query(default=None, max_length=40),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    now: datetime = Depends(request_now),
    supplier: SupplierClient = Depends(get_supplier),
) -> FlightSearchPage:
    origin, destination = origin.upper(), destination.upper()
    if origin == destination:
        raise validation_error("destination", "Origin and destination must differ")
    if departure_date < agent_today(now):
        raise validation_error("departure_date", "Departure date is in the past")
    policy.validate_return_date(departure_date, return_date)
    policy.validate_counts(adults, children, infants, field="adults")
    seats = adults + children

    outbound = bookable_flights(
        supplier.search_flights(origin, destination, departure_date),
        seats,
        now,
        max_price,
        airline,
        sort,
    )
    result = policy.paginate(outbound, page, page_size)
    inbound = None
    if return_date is not None:
        inbound = bookable_flights(
            supplier.search_flights(destination, origin, return_date),
            seats,
            now,
            max_price,
            airline,
            sort,
        )
    return FlightSearchPage(
        items=result.items,
        page=page,
        page_size=page_size,
        total=result.total,
        total_pages=result.total_pages,
        return_flights=inbound,
    )


def to_hotel_result(hotel: SupplierHotel, nights: int, rooms: int) -> HotelResult:
    return HotelResult(
        id=hotel.id,
        name=hotel.name,
        city=hotel.city,
        city_name=hotel.city_name,
        country=hotel.country,
        stars=hotel.stars,
        price_per_night=hotel.price_per_night,
        nights=nights,
        total_price=float(policy.hotel_total(policy.money(hotel.price_per_night), nights, rooms)),
        currency=hotel.currency,
        rooms_available=hotel.rooms_available,
        international=hotel.international,
    )


@router.get("/hotels/search", response_model=HotelSearchPage)
def search_hotels(
    city: str = Query(pattern=IATA),
    check_in: date = Query(),
    check_out: date = Query(),
    rooms: int = Query(default=1, ge=1, le=9),
    adults: int = Query(default=1, ge=1, le=18),
    min_stars: int = Query(default=1, ge=1, le=5),
    max_price: float | None = Query(default=None, gt=0),
    sort: HotelSort = HotelSort.PRICE_ASC,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    now: datetime = Depends(request_now),
    supplier: SupplierClient = Depends(get_supplier),
) -> HotelSearchPage:
    nights = policy.validate_stay(check_in, check_out, agent_today(now))
    if adults > rooms * 3:
        raise validation_error("adults", "At most 3 adults per room")
    hotels = [
        to_hotel_result(h, nights, rooms)
        for h in supplier.search_hotels(city.upper())
        if h.rooms_available >= rooms
        and h.stars >= min_stars
        and (max_price is None or h.price_per_night <= max_price)
    ]
    key, reverse = HOTEL_SORT_KEYS[sort]
    result = policy.paginate(sorted(hotels, key=key, reverse=reverse), page, page_size)
    return HotelSearchPage(
        items=result.items,
        page=page,
        page_size=page_size,
        total=result.total,
        total_pages=result.total_pages,
    )
