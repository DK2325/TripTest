"""Objects handed to tests by fixtures."""

from dataclasses import dataclass
from typing import Any

from tests.core.clients import BookingClient


@dataclass(frozen=True)
class Agent:
    """An isolated agent created for one test, with an authenticated client."""

    id: str
    email: str
    password: str
    name: str
    initial_balance: float
    token: str
    client: BookingClient


@dataclass(frozen=True)
class BookedTrip:
    agent: Agent
    item: dict[str, Any]
    booking: dict[str, Any]
