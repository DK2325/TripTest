from datetime import UTC, datetime

from pydantic import BaseModel, Field

from supplier_service.behaviour import Mode
from supplier_service.models import Flight, Hotel


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class FlightOut(BaseModel):
    id: str
    kind: str = "flight"
    flight_no: str
    airline: str
    origin: str
    destination: str
    origin_tz: str
    destination_tz: str
    depart_at: datetime
    arrive_at: datetime
    duration_minutes: int
    price: float
    currency: str = "INR"
    seats_available: int
    international: bool

    @classmethod
    def of(cls, flight: Flight, seats_available: int | None = None) -> "FlightOut":
        depart, arrive = _utc(flight.depart_at), _utc(flight.arrive_at)
        return cls(
            id=flight.id,
            flight_no=flight.flight_no,
            airline=flight.airline,
            origin=flight.origin,
            destination=flight.destination,
            origin_tz=flight.origin_tz,
            destination_tz=flight.destination_tz,
            depart_at=depart,
            arrive_at=arrive,
            duration_minutes=int((arrive - depart).total_seconds() // 60),
            price=float(flight.price),
            seats_available=flight.seats_available if seats_available is None else seats_available,
            international=flight.international,
        )


class HotelOut(BaseModel):
    id: str
    kind: str = "hotel"
    name: str
    city: str
    city_name: str
    country: str
    timezone: str
    stars: int
    price_per_night: float
    currency: str = "INR"
    rooms_available: int
    international: bool

    @classmethod
    def of(cls, hotel: Hotel, rooms_available: int | None = None) -> "HotelOut":
        return cls(
            id=hotel.id,
            name=hotel.name,
            city=hotel.city,
            city_name=hotel.city_name,
            country=hotel.country,
            timezone=hotel.timezone,
            stars=hotel.stars,
            price_per_night=float(hotel.price_per_night),
            rooms_available=hotel.rooms_available if rooms_available is None else rooms_available,
            international=hotel.international,
        )


class FlightSearchOut(BaseModel):
    flights: list[FlightOut]


class HotelSearchOut(BaseModel):
    hotels: list[HotelOut]


class QuantityIn(BaseModel):
    quantity: int = Field(ge=1, le=9)


class ReserveIn(QuantityIn):
    booking_ref: str = Field(min_length=1, max_length=40)


class QuoteOut(BaseModel):
    item_id: str
    kind: str
    unit_price: float
    currency: str = "INR"
    available: bool
    units_available: int
    quoted_at: datetime
    item: FlightOut | HotelOut


class InventoryOut(BaseModel):
    item_id: str
    booking_ref: str
    quantity: int
    units_available: int


class FlightCreate(BaseModel):
    """Test-support: create a flight with exact times and seats."""

    flight_no: str = Field(default="TT-900", max_length=12)
    airline: str = Field(default="TestAir", max_length=40)
    origin: str = Field(min_length=3, max_length=3)
    destination: str = Field(min_length=3, max_length=3)
    origin_tz: str = "Asia/Kolkata"
    destination_tz: str = "Asia/Kolkata"
    depart_at: datetime
    duration_minutes: int = Field(default=120, ge=10, le=1200)
    price: float = Field(default=5000, gt=0)
    seats: int = Field(default=10, ge=0, le=500)
    international: bool = False


class HotelCreate(BaseModel):
    name: str = Field(default="Test Stay", max_length=80)
    city: str = Field(min_length=3, max_length=3)
    city_name: str = "Test City"
    country: str = Field(default="IN", min_length=2, max_length=2)
    timezone: str = "Asia/Kolkata"
    stars: int = Field(default=3, ge=1, le=5)
    price_per_night: float = Field(default=4000, gt=0)
    rooms: int = Field(default=10, ge=0, le=500)


class BehaviourIn(BaseModel):
    mode: Mode
    target: str = Field(default="*", max_length=40)
    delay_seconds: float = Field(default=5.0, ge=0, le=30)


class BehaviourOut(BaseModel):
    rules: dict[str, dict[str, object]]
