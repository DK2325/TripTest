"""Agents shared by booking-service (accounts) and wallet-service (balances) seeds."""

from dataclasses import dataclass
from decimal import Decimal

DEMO_PASSWORD = "Travel@123"


@dataclass(frozen=True)
class SeedAgent:
    id: str
    email: str
    name: str
    agency: str
    balance: Decimal


DEMO_AGENTS = [
    SeedAgent(
        "AG000001", "riya@skyways.example.com", "Riya Sharma", "Skyways Holidays", Decimal("500000")
    ),
    SeedAgent(
        "AG000002",
        "arjun@globetrek.example.com",
        "Arjun Mehta",
        "GlobeTrek Travels",
        Decimal("150000"),
    ),
    SeedAgent(
        "AG000003", "meera@budgettrips.example.com", "Meera Iyer", "Budget Trips", Decimal("5000")
    ),
]

# Large balances so load tests never run out of money.
PERF_AGENTS = [
    SeedAgent(
        f"AG9000{i:02d}",
        f"perf{i:02d}@load.example.com",
        f"Perf Agent {i:02d}",
        "Load Test Co",
        Decimal("100000000"),
    )
    for i in range(1, 11)
]

ALL_AGENTS = DEMO_AGENTS + PERF_AGENTS
