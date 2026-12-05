"""Failure injection: the supplier is slow, down, sold out or sends garbage.

Expected behaviour: a clear, typed error for the agent and no side effects - no booking,
no wallet movement, no seat held.
"""

import allure
import pytest

from tests.core.actors import Agent
from tests.core.assertions import assert_error, assert_money, assert_status
from tests.core.timeutil import local_date
from tests.data.factories import flight_booking

pytestmark = [
    pytest.mark.edge,
    pytest.mark.api,
    pytest.mark.regression,
    allure.feature("Supplier resilience"),
]

SUPPLIER_TIMEOUT_SECONDS = 3  # booking-service setting (docker-compose)

FAILURES = [
    pytest.param("error_500", None, 502, "SUPPLIER_ERROR", id="supplier-500"),
    pytest.param("malformed_json", None, 502, "SUPPLIER_BAD_RESPONSE", id="malformed-json"),
    pytest.param("slow", SUPPLIER_TIMEOUT_SECONDS + 2, 504, "SUPPLIER_TIMEOUT", id="timeout"),
    pytest.param("sold_out", None, 409, "SOLD_OUT", id="sold-out"),
]


def assert_no_side_effects(agent: Agent, supplier_api, flight: dict) -> None:
    with allure.step("no booking, no money moved, no seat held"):
        assert assert_status(agent.client.list_bookings(), 200)["total"] == 0
        assert_money(assert_status(agent.client.wallet(), 200)["balance"], agent.initial_balance)
        types = [t["type"] for t in assert_status(agent.client.transactions(), 200)["items"]]
        assert types == ["TOPUP"]
        seats = assert_status(supplier_api.get_item(flight["id"]), 200)["seats_available"]
        assert seats == flight["seats_available"]


@pytest.mark.parametrize(("mode", "delay", "status", "code"), FAILURES)
def test_booking_when_supplier_fails(
    agent: Agent, flight: dict, supplier_api, supplier_behaviour, mode, delay, status, code
) -> None:
    supplier_behaviour(mode, flight["id"], delay_seconds=delay)
    assert_error(agent.client.create_booking(flight_booking(flight)), status, code)
    supplier_api.clear_behaviour(flight["id"])  # so the side-effect check can read the item
    assert_no_side_effects(agent, supplier_api, flight)


@pytest.mark.parametrize(("mode", "delay", "status", "code"), FAILURES[:3])
def test_search_when_supplier_fails(
    agent: Agent, flight: dict, supplier_behaviour, mode, delay, status, code
) -> None:
    supplier_behaviour(mode, f"{flight['origin']}-{flight['destination']}", delay_seconds=delay)
    params = {
        "origin": flight["origin"],
        "destination": flight["destination"],
        "departure_date": local_date(flight["depart_at"]).isoformat(),
    }
    assert_error(agent.client.search_flights(**params), status, code)


def test_sold_out_search_shows_empty_results(
    agent: Agent, flight: dict, supplier_behaviour
) -> None:
    supplier_behaviour("sold_out", f"{flight['origin']}-{flight['destination']}")
    params = {
        "origin": flight["origin"],
        "destination": flight["destination"],
        "departure_date": local_date(flight["depart_at"]).isoformat(),
    }
    assert assert_status(agent.client.search_flights(**params), 200)["total"] == 0


def test_slow_supplier_within_timeout_still_books(
    agent: Agent, flight: dict, supplier_behaviour
) -> None:
    supplier_behaviour("slow", flight["id"], delay_seconds=1)
    booking = agent.client.create_booking(flight_booking(flight))
    assert_status(booking, 201)
    assert booking.elapsed.total_seconds() >= 1


def test_failure_on_one_flight_does_not_leak_to_others(
    agent: Agent, flight_factory, supplier_behaviour
) -> None:
    broken, healthy = flight_factory(), flight_factory()
    supplier_behaviour("error_500", broken["id"])
    assert_error(agent.client.create_booking(flight_booking(broken)), 502, "SUPPLIER_ERROR")
    assert_status(agent.client.create_booking(flight_booking(healthy)), 201)


def test_supplier_recovers_after_reset(
    agent: Agent, flight: dict, supplier_api, supplier_behaviour
) -> None:
    supplier_behaviour("error_500", flight["id"])
    assert_error(agent.client.create_booking(flight_booking(flight)), 502, "SUPPLIER_ERROR")
    supplier_api.clear_behaviour(flight["id"])
    assert_status(agent.client.create_booking(flight_booking(flight)), 201)
