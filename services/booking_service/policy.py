"""Pure business rules: pricing, refunds, passenger validation, pagination.

No I/O lives here, so every rule can be unit tested at its boundaries in microseconds.
"""

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from booking_service.schemas import PassengerIn, PassengerType
from common.bugs import Bug, is_active
from common.errors import APIError, validation_error

MAX_SEATED_PASSENGERS = 9
INFANT_FARE_RATIO = Decimal("0.10")
MAX_STAY_NIGHTS = 30
FULL_REFUND_AFTER = timedelta(hours=72)
HALF_REFUND_FROM = timedelta(hours=24)
CHANGE_CUTOFF = timedelta(hours=24)
REFUND_POLICY_TEXT = "100% if more than 72h before travel, 50% between 24h and 72h, 0% under 24h"


def money(value: Decimal | float | int | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------------- passengers


@dataclass(frozen=True)
class PassengerCounts:
    adults: int
    children: int
    infants: int

    @property
    def seated(self) -> int:
        return self.adults + self.children


def validate_counts(adults: int, children: int, infants: int, field: str = "passengers") -> None:
    if adults < 1:
        raise validation_error(field, "At least one adult is required")
    if adults + children > MAX_SEATED_PASSENGERS:
        raise validation_error(field, f"At most {MAX_SEATED_PASSENGERS} seated passengers allowed")
    if infants > adults and not is_active(Bug.INFANT_WITHOUT_ADULT):
        raise validation_error(field, "Each infant must travel on the lap of an adult")


def count_passengers(passengers: list[PassengerIn]) -> PassengerCounts:
    counts = PassengerCounts(
        adults=sum(p.type == PassengerType.ADULT for p in passengers),
        children=sum(p.type == PassengerType.CHILD for p in passengers),
        infants=sum(p.type == PassengerType.INFANT for p in passengers),
    )
    validate_counts(counts.adults, counts.children, counts.infants)
    return counts


def age_on(date_of_birth: date, on: date) -> int:
    years = on.year - date_of_birth.year
    if (on.month, on.day) < (date_of_birth.month, date_of_birth.day):
        years -= 1
    return years


def type_for_age(age: int) -> PassengerType:
    if age < 2:
        return PassengerType.INFANT
    if age < 12:
        return PassengerType.CHILD
    return PassengerType.ADULT


def validate_ages(passengers: list[PassengerIn], travel_date: date) -> None:
    for index, pax in enumerate(passengers):
        if pax.date_of_birth > travel_date:
            raise validation_error(
                f"passengers.{index}.date_of_birth", "Date of birth is after the travel date"
            )
        expected = type_for_age(age_on(pax.date_of_birth, travel_date))
        if expected != pax.type:
            raise validation_error(
                f"passengers.{index}.type",
                f"Passenger is {expected.value} by age on the travel date, not {pax.type.value}",
            )


def validate_passports(passengers: list[PassengerIn]) -> None:
    for index, pax in enumerate(passengers):
        if not pax.passport_number:
            raise validation_error(
                f"passengers.{index}.passport_number",
                "Passport number is required for international travel",
            )


# --------------------------------------------------------------------------- dates


def validate_return_date(departure: date, return_date: date | None) -> None:
    if return_date is None or is_active(Bug.RETURN_BEFORE_DEPARTURE):
        return
    if return_date < departure:
        raise validation_error("return_date", "Return date cannot be before the departure date")


def validate_stay(check_in: date | None, check_out: date | None, today: date) -> int:
    if check_in is None or check_out is None:
        raise validation_error("check_in", "check_in and check_out are required for hotels")
    if check_in < today:
        raise validation_error("check_in", "Check-in date is in the past")
    nights = (check_out - check_in).days
    if nights < 1:
        raise validation_error("check_out", "Check-out must be after check-in")
    if nights > MAX_STAY_NIGHTS:
        raise validation_error("check_out", f"Stays are limited to {MAX_STAY_NIGHTS} nights")
    return nights


# --------------------------------------------------------------------------- money


def flight_total(unit_price: Decimal, counts: PassengerCounts) -> Decimal:
    infant_fare = money(unit_price * INFANT_FARE_RATIO)
    return money(unit_price * counts.seated + infant_fare * counts.infants)


def hotel_total(unit_price: Decimal, nights: int, rooms: int) -> Decimal:
    return money(unit_price * nights * rooms)


def validate_change_window(travel_start: datetime, now: datetime) -> None:
    """Date changes close 24h before departure; exactly 24h is still allowed."""
    if travel_start - now < CHANGE_CUTOFF:
        raise APIError(
            422,
            "MODIFICATION_WINDOW_CLOSED",
            "Travel dates can only be changed up to 24 hours before departure",
        )


def refund_percentage(travel_start: datetime, now: datetime) -> int:
    """100% strictly above 72h, 50% from 24h to 72h inclusive, 0% below 24h."""
    remaining = travel_start - now
    if is_active(Bug.REFUND_BOUNDARY):
        # BUG-02: inclusive/exclusive boundaries swapped.
        if remaining >= FULL_REFUND_AFTER:
            return 100
        return 50 if remaining > HALF_REFUND_FROM else 0
    if remaining > FULL_REFUND_AFTER:
        return 100
    return 50 if remaining >= HALF_REFUND_FROM else 0


def refund_amount(total: Decimal, percentage: int) -> Decimal:
    return money(total * percentage / 100)


# --------------------------------------------------------------------------- pagination


@dataclass(frozen=True)
class PageSlice[T]:
    items: list[T]
    total: int
    total_pages: int


def paginate[T](items: list[T], page: int, page_size: int) -> PageSlice[T]:
    total = len(items)
    total_pages = math.ceil(total / page_size) if total else 0
    start = (page - 1) * page_size
    end = min(start + page_size, total)
    if is_active(Bug.PAGINATION_LAST):
        end = min(start + page_size, total - 1)  # BUG-09: off-by-one drops the final item
    return PageSlice(items=items[start:end], total=total, total_pages=total_pages)
