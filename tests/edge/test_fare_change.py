"""Supplier re-prices between search and booking: the agent must see and accept the change."""

from datetime import timedelta

import allure
import pytest

from tests.core.actors import Agent
from tests.core.assertions import assert_error, assert_money, assert_status, first
from tests.core.timeutil import ist_today
from tests.data.factories import flight_booking, hotel_booking, idempotency_key

pytestmark = [
    pytest.mark.edge,
    pytest.mark.api,
    pytest.mark.regression,
    allure.feature("Fare re-confirmation"),
]

PRICE_CHANGE = 1.12


@allure.severity(allure.severity_level.CRITICAL)
@pytest.mark.catches("BUG-04")
def test_fare_change_is_reported_not_silently_charged(
    agent: Agent, flight_factory, supplier_behaviour
) -> None:
    flight = flight_factory(price=5000)
    supplier_behaviour("price_changed", flight["id"])

    response = agent.client.create_booking(flight_booking(flight, adults=2, infants=1))

    error = assert_error(response, 409, "FARE_CHANGED")
    assert error["details"] == {
        "expected_unit_price": 5000.0,
        "current_unit_price": 5600.0,
        "new_total": 5600.0 * 2 + 560.0,
    }
    assert_money(assert_status(agent.client.wallet(), 200)["balance"], agent.initial_balance)


@pytest.mark.catches("BUG-04")
def test_accepting_the_new_fare_charges_the_new_price(
    agent: Agent, flight_factory, supplier_behaviour
) -> None:
    flight = flight_factory(price=5000)
    supplier_behaviour("price_changed", flight["id"])
    body = flight_booking(flight)
    rejection = assert_error(agent.client.create_booking(body), 409, "FARE_CHANGED")

    with allure.step("agent accepts: resubmit with the confirmed price and a new key"):
        body["expected_unit_price"] = rejection["details"]["current_unit_price"]
        booking = assert_status(agent.client.create_booking(body, key=idempotency_key()), 201)

    assert_money(booking["unit_price"], 5000 * PRICE_CHANGE)
    assert_money(booking["total_amount"], 5000 * PRICE_CHANGE)
    items = assert_status(agent.client.transactions(), 200)["items"]
    debit = first(items, f"wallet transaction for agent {agent.id}")
    assert_money(debit["amount"], 5000 * PRICE_CHANGE)


@pytest.mark.catches("BUG-04")
def test_hotel_fare_change_is_reported(agent: Agent, hotel_factory, supplier_behaviour) -> None:
    hotel = hotel_factory(price_per_night=4000)
    supplier_behaviour("price_changed", hotel["city"])  # city-scoped rule
    body = hotel_booking(hotel, ist_today() + timedelta(days=9), nights=2)
    error = assert_error(agent.client.create_booking(body), 409, "FARE_CHANGED")
    assert error["details"]["new_total"] == 4480.0 * 2


def test_unchanged_price_books_first_time(agent: Agent, flight: dict) -> None:
    assert_status(agent.client.create_booking(flight_booking(flight)), 201)


@pytest.mark.negative
def test_stale_lower_price_from_client_is_also_rejected(agent: Agent, flight: dict) -> None:
    """The server price is the source of truth in both directions."""
    body = flight_booking(flight, expected_unit_price=flight["price"] - 1)
    assert_error(agent.client.create_booking(body), 409, "FARE_CHANGED")
