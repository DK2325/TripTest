"""Many agents racing for the last seats. Threads fire real HTTP requests at once; the
supplier must hand out exactly as many seats as exist."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import allure
import pytest

from tests.core.assertions import assert_status
from tests.data.factories import flight_booking

pytestmark = [
    pytest.mark.edge,
    pytest.mark.api,
    pytest.mark.regression,
    allure.feature("Concurrency"),
]


def race(agents, flight: dict) -> list[int]:
    """All threads wait at a barrier, then book simultaneously."""
    barrier = Barrier(len(agents))
    bodies = [flight_booking(flight) for _ in agents]

    def book(index: int) -> int:
        barrier.wait()
        return agents[index].client.create_booking(bodies[index]).status_code

    with ThreadPoolExecutor(max_workers=len(agents)) as pool:
        return list(pool.map(book, range(len(agents))))


@allure.severity(allure.severity_level.BLOCKER)
@pytest.mark.catches("BUG-07")
def test_last_seat_is_sold_exactly_once(agent_factory, flight_factory, supplier_api) -> None:
    flight = flight_factory(seats=1)
    agents = [agent_factory() for _ in range(6)]

    statuses = race(agents, flight)

    assert statuses.count(201) == 1, f"oversold the last seat: {statuses}"
    assert statuses.count(409) == 5, statuses
    assert assert_status(supplier_api.get_item(flight["id"]), 200)["seats_available"] == 0
    charged = [
        a for a in agents if assert_status(a.client.wallet(), 200)["balance"] < a.initial_balance
    ]
    assert len(charged) == 1, "only the winner may be charged"


@pytest.mark.catches("BUG-07")
def test_three_seats_six_buyers(agent_factory, flight_factory, supplier_api) -> None:
    flight = flight_factory(seats=3)
    agents = [agent_factory() for _ in range(6)]

    statuses = race(agents, flight)

    assert statuses.count(201) == 3, statuses
    assert assert_status(supplier_api.get_item(flight["id"]), 200)["seats_available"] == 0


def test_cancellation_returns_seat_for_the_next_buyer(agent_factory, flight_factory) -> None:
    flight = flight_factory(seats=1)
    first, second = agent_factory(), agent_factory()
    booking = assert_status(first.client.create_booking(flight_booking(flight)), 201)
    assert second.client.create_booking(flight_booking(flight)).status_code == 409
    assert_status(first.client.cancel(booking["id"]), 200)
    assert_status(second.client.create_booking(flight_booking(flight)), 201)
