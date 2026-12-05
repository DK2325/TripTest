from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field

from booking_service.models import Agent, Booking, Passenger

NAME_PATTERN = r"^[A-Za-z][A-Za-z '\-]*$"
PASSPORT_PATTERN = r"^[A-Z0-9]{6,9}$"


def utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


# --------------------------------------------------------------------------- auth / agents


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AgentOut(BaseModel):
    id: str
    email: str
    name: str
    agency_name: str

    @classmethod
    def of(cls, agent: Agent) -> "AgentOut":
        return cls(id=agent.id, email=agent.email, name=agent.name, agency_name=agent.agency_name)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    agent: AgentOut


class AgentCreate(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=80)
    agency_name: str = Field(default="Test Agency", min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    initial_balance: float = Field(default=100000, ge=0, le=1_000_000_000)


class AgentCreated(AgentOut):
    balance: float


# --------------------------------------------------------------------------- search


class FlightSort(StrEnum):
    PRICE_ASC = "price_asc"
    PRICE_DESC = "price_desc"
    DEPARTURE = "departure"
    DURATION = "duration"


class HotelSort(StrEnum):
    PRICE_ASC = "price_asc"
    PRICE_DESC = "price_desc"
    STARS_DESC = "stars_desc"


class FlightResult(BaseModel):
    id: str
    flight_no: str
    airline: str
    origin: str
    destination: str
    departure_utc: datetime
    arrival_utc: datetime
    departure_local: str
    arrival_local: str
    arrival_day_offset: int
    duration_minutes: int
    price: float
    currency: str
    seats_available: int
    international: bool


class HotelResult(BaseModel):
    id: str
    name: str
    city: str
    city_name: str
    country: str
    stars: int
    price_per_night: float
    nights: int
    total_price: float
    currency: str
    rooms_available: int
    international: bool


class Page(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class FlightSearchPage(Page):
    items: list[FlightResult]
    return_flights: list[FlightResult] | None = None


class HotelSearchPage(Page):
    items: list[HotelResult]


# --------------------------------------------------------------------------- bookings


class PassengerType(StrEnum):
    ADULT = "adult"
    CHILD = "child"
    INFANT = "infant"


class PassengerIn(BaseModel):
    type: PassengerType
    first_name: str = Field(min_length=1, max_length=50, pattern=NAME_PATTERN)
    last_name: str = Field(min_length=1, max_length=50, pattern=NAME_PATTERN)
    date_of_birth: date
    passport_number: str | None = Field(default=None, pattern=PASSPORT_PATTERN)
    nationality: str = Field(default="IN", min_length=2, max_length=2)


class BookingCreate(BaseModel):
    type: Literal["flight", "hotel"]
    item_id: str = Field(min_length=3, max_length=40)
    expected_unit_price: float = Field(gt=0)
    passengers: list[PassengerIn] = Field(min_length=1, max_length=18)
    check_in: date | None = None
    check_out: date | None = None
    rooms: int = Field(default=1, ge=1, le=9)
    contact_email: EmailStr | None = None


class PassengerOut(BaseModel):
    type: str
    first_name: str
    last_name: str
    date_of_birth: date
    passport_number: str | None
    nationality: str

    @classmethod
    def of(cls, pax: Passenger) -> "PassengerOut":
        return cls(
            type=pax.pax_type,
            first_name=pax.first_name,
            last_name=pax.last_name,
            date_of_birth=pax.date_of_birth,
            passport_number=pax.passport_number,
            nationality=pax.nationality,
        )


class BookingSummary(BaseModel):
    id: str
    type: str
    item_id: str
    status: str
    currency: str
    total_amount: float
    refund_amount: float | None
    travel_start: datetime
    travel_end: datetime
    details: dict[str, Any]
    passenger_count: int
    created_at: datetime
    cancelled_at: datetime | None

    @classmethod
    def of(cls, booking: Booking) -> "BookingSummary":
        return cls(**_summary_fields(booking))


class BookingOut(BookingSummary):
    agent_id: str
    unit_price: float
    quantity: int
    modification_count: int
    passengers: list[PassengerOut]

    @classmethod
    def of(cls, booking: Booking) -> "BookingOut":
        return cls(
            **_summary_fields(booking),
            agent_id=booking.agent_id,
            unit_price=float(booking.unit_price),
            quantity=booking.quantity,
            modification_count=booking.modification_count or 0,
            passengers=[PassengerOut.of(p) for p in booking.passengers],
        )


def _summary_fields(booking: Booking) -> dict[str, Any]:
    return {
        "id": booking.id,
        "type": booking.type,
        "item_id": booking.item_id,
        "status": booking.status,
        "currency": booking.currency,
        "total_amount": float(booking.total_amount),
        "refund_amount": None if booking.refund_amount is None else float(booking.refund_amount),
        "travel_start": utc(booking.travel_start),
        "travel_end": utc(booking.travel_end),
        "details": booking.details,
        "passenger_count": len(booking.passengers),
        "created_at": utc(booking.created_at),
        "cancelled_at": utc(booking.cancelled_at),
    }


class TravelDateChange(BaseModel):
    new_item_id: str = Field(min_length=3, max_length=40)
    expected_unit_price: float = Field(gt=0)


class ModificationOut(BaseModel):
    booking: BookingOut
    previous_item_id: str
    previous_travel_start: datetime
    previous_total: float
    new_total: float
    fare_difference: float
    wallet_action: Literal["CHARGED", "REFUNDED", "NONE"]


class BookingPage(Page):
    items: list[BookingSummary]


class RefundPreview(BaseModel):
    booking_id: str
    total_amount: float
    hours_before_travel: float
    refund_percentage: int
    refund_amount: float
    policy: str


# --------------------------------------------------------------------------- wallet (BFF)


class WalletOut(BaseModel):
    agent_id: str
    balance: float
    currency: str


class TransactionOut(BaseModel):
    id: int
    type: str
    amount: float
    balance_after: float
    reference: str
    booking_ref: str | None
    description: str
    created_at: datetime


class TransactionPage(Page):
    items: list[TransactionOut]
