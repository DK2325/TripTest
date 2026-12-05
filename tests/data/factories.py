"""Test-data factories (Faker, en_IN locale).

Factories return plain dicts shaped like API payloads. Every value can be overridden, so a
negative test states only the field it breaks: `passenger(first_name="")`.
"""

import random
import re
import string
import uuid
from datetime import date, timedelta
from typing import Any

from faker import Faker

fake = Faker("en_IN")
_NAME_SAFE = re.compile(r"[^A-Za-z '\-]")
SEEDED_AIRPORTS = {"DEL", "BOM", "BLR", "GOI", "DXB", "SIN", "BKK"}


def idempotency_key() -> str:
    return f"it-{uuid.uuid4()}"


def unique_suffix(length: int = 8) -> str:
    return uuid.uuid4().hex[:length]


def _name(raw: str) -> str:
    cleaned = _NAME_SAFE.sub("", raw).strip()
    return cleaned or "Test"


def passport_number() -> str:
    return random.choice(string.ascii_uppercase) + "".join(random.choices(string.digits, k=7))


def date_of_birth(pax_type: str, travel_date: date) -> date:
    """A birth date that makes the passenger the given type on the travel date."""
    if pax_type == "infant":
        return travel_date - timedelta(days=random.randint(150, 540))
    if pax_type == "child":
        return travel_date - timedelta(days=random.randint(5 * 366, 10 * 365))
    return travel_date - timedelta(days=random.randint(25 * 366, 60 * 365))


def passenger(
    pax_type: str = "adult",
    travel_date: date | None = None,
    international: bool = False,
    **overrides: Any,
) -> dict[str, Any]:
    travel_date = travel_date or date.today() + timedelta(days=30)
    data: dict[str, Any] = {
        "type": pax_type,
        "first_name": _name(fake.first_name()),
        "last_name": _name(fake.last_name()),
        "date_of_birth": date_of_birth(pax_type, travel_date).isoformat(),
        "passport_number": passport_number() if international else None,
        "nationality": "IN",
    }
    data.update(overrides)
    return data


def passengers(
    adults: int = 1,
    children: int = 0,
    infants: int = 0,
    travel_date: date | None = None,
    international: bool = False,
) -> list[dict[str, Any]]:
    mix = ["adult"] * adults + ["child"] * children + ["infant"] * infants
    return [passenger(t, travel_date, international) for t in mix]


def flight_booking(
    flight: dict[str, Any], adults: int = 1, children: int = 0, infants: int = 0, **overrides: Any
) -> dict[str, Any]:
    """Booking payload for a flight dict as returned by search or the supplier admin API."""
    travel_date = date.fromisoformat(str(flight.get("depart_at") or flight["departure_utc"])[:10])
    body: dict[str, Any] = {
        "type": "flight",
        "item_id": flight["id"],
        "expected_unit_price": flight["price"],
        "passengers": passengers(adults, children, infants, travel_date, flight["international"]),
    }
    body.update(overrides)
    return body


def hotel_booking(
    hotel: dict[str, Any],
    check_in: date,
    nights: int = 2,
    rooms: int = 1,
    guests: int = 1,
    **overrides: Any,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": "hotel",
        "item_id": hotel["id"],
        "expected_unit_price": hotel["price_per_night"],
        "check_in": check_in.isoformat(),
        "check_out": (check_in + timedelta(days=nights)).isoformat(),
        "rooms": rooms,
        "passengers": passengers(
            guests, travel_date=check_in, international=hotel["international"]
        ),
    }
    body.update(overrides)
    return body


def agent_payload(balance: float = 100_000, **overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "email": f"qa.{unique_suffix(12)}@agents.example.com",
        "name": _name(fake.name()),
        "agency_name": f"{_name(fake.last_name())} Travels",
        "password": f"Qa!{unique_suffix(10)}",
        "initial_balance": balance,
    }
    data.update(overrides)
    return data


def unique_route() -> tuple[str, str]:
    """Two random IATA-like codes outside the seeded network, so searches on this route only
    ever see the inventory the current test created (parallel-safe)."""
    while True:
        origin, destination = ("".join(random.choices(string.ascii_uppercase, k=3)) for _ in "od")
        if origin != destination and not {origin, destination} & SEEDED_AIRPORTS:
            return origin, destination


def unique_city() -> str:
    return unique_route()[0]
