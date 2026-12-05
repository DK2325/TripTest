from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import pytest

from tests.core.timeutil import at_local, ist_today
from tests.data.factories import unique_route


@dataclass(frozen=True)
class RouteFixture:
    origin: str
    destination: str
    day: date
    flights: list[dict[str, Any]]

    def search(self, **extra: Any) -> dict[str, Any]:
        return {
            "origin": self.origin,
            "destination": self.destination,
            "departure_date": self.day.isoformat(),
            **extra,
        }


# (local departure, duration, price, airline): sort orders differ for every sort key.
ROUTE_PLAN = [
    ("06:00", 150, 7000.0, "AlphaAir"),
    ("12:00", 90, 5000.0, "BetaAir"),
    ("21:00", 120, 6000.0, "AlphaAir"),
]


@pytest.fixture
def route_flights(flight_factory: Callable[..., dict[str, Any]]) -> RouteFixture:
    """Three flights on a private route, 10 days out, with distinct price/time/duration."""
    origin, destination = unique_route()
    day = ist_today() + timedelta(days=10)
    flights = [
        flight_factory(
            route=(origin, destination),
            depart_at=at_local(day, hhmm),
            duration_minutes=duration,
            price=price,
            airline=airline,
            flight_no=f"{airline[:2].upper()}-{index}",
        )
        for index, (hhmm, duration, price, airline) in enumerate(ROUTE_PLAN, start=1)
    ]
    return RouteFixture(origin, destination, day, flights)
