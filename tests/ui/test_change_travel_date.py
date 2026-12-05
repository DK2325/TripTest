"""Change travel date from booking history: the fare difference is shown before confirming,
then the updated booking and wallet. The rules themselves are covered at the API level in
tests/api/test_booking_modification.py; these tests prove the screen shows and sends the
right thing, and cross-check every outcome against the API."""

from datetime import timedelta
from typing import Any

import allure
import pytest

from tests.core.actors import Agent
from tests.core.assertions import assert_status
from tests.core.timeutil import at_local, ist_today
from tests.data.factories import flight_booking
from tests.ui.pages import ChangeDatePage

pytestmark = [
    pytest.mark.ui,
    pytest.mark.regression,
    allure.feature("Agent portal (UI)"),
    allure.story("Change travel date"),
]

TRAVEL_DAY = ist_today() + timedelta(days=10)
NEW_DAY = TRAVEL_DAY + timedelta(days=3)
BALANCE = 50_000.0
ORIGINAL_FARE = 5000.0


def book(agent: Agent, flight: dict[str, Any]) -> dict[str, Any]:
    return assert_status(agent.client.create_booking(flight_booking(flight)), 201)


@pytest.fixture
def trip(agent_factory, flight_factory) -> tuple[Agent, dict[str, Any], dict[str, Any]]:
    """An agent with one confirmed one-adult booking at INR 5,000 on a route of its own."""
    agent = agent_factory(balance=BALANCE)
    flight = flight_factory(depart_at=at_local(TRAVEL_DAY, "09:00"), price=ORIGINAL_FARE)
    return agent, flight, book(agent, flight)


def open_change_date(signed_in, agent: Agent, booking_id: str) -> ChangeDatePage:
    history = signed_in(agent).nav.go_to_bookings()
    assert history.can_change_date(booking_id)
    return history.open_change_date(booking_id)


def later_flight(flight_factory, flight: dict[str, Any], price: float) -> dict[str, Any]:
    route = (flight["origin"], flight["destination"])
    return flight_factory(route=route, depart_at=at_local(NEW_DAY, "10:30"), price=price)


@allure.severity(allure.severity_level.CRITICAL)
@pytest.mark.smoke
def test_date_change_to_a_dearer_flight_charges_the_difference(signed_in, trip, flight_factory):
    agent, flight, booking = trip
    target = later_flight(flight_factory, flight, price=6200)
    page = open_change_date(signed_in, agent, booking["id"])
    assert page.current_total() == "₹5,000.00"

    outcome = page.search(NEW_DAY)
    assert outcome == "change-options", f"expected {target['id']} on {NEW_DAY}, page: {outcome}"
    preview = page.choose(target["id"])
    assert preview.new_total == "₹6,200.00"
    assert preview.difference == "+₹1,200.00"
    assert preview.action == "CHARGE"
    assert "₹1,200.00 will be charged" in preview.message

    assert page.confirm() == "change-result"
    result = page.result()
    assert result.item_id == target["id"]
    assert result.total == "₹6,200.00"
    assert result.action == "CHARGED"
    assert result.balance == BALANCE - ORIGINAL_FARE - 1200

    with allure.step("API agrees: booking moved, wallet charged the difference once"):
        api_booking = assert_status(agent.client.get_booking(booking["id"]), 200)
        assert api_booking["item_id"] == target["id"]
        assert api_booking["total_amount"] == 6200
        assert api_booking["modification_count"] == 1
        assert assert_status(agent.client.wallet(), 200)["balance"] == result.balance

    history = page.back_to_bookings()
    assert history.travel_date(booking["id"]) == NEW_DAY.isoformat()


@allure.severity(allure.severity_level.CRITICAL)
def test_date_change_to_a_cheaper_flight_refunds_the_difference(signed_in, trip, flight_factory):
    agent, flight, booking = trip
    target = later_flight(flight_factory, flight, price=4100)
    page = open_change_date(signed_in, agent, booking["id"])

    outcome = page.search(NEW_DAY)
    assert outcome == "change-options", f"expected {target['id']} on {NEW_DAY}, page: {outcome}"
    preview = page.choose(target["id"])
    assert preview.new_total == "₹4,100.00"
    assert preview.difference == "−₹900.00"
    assert preview.action == "REFUND"
    assert "₹900.00 will be refunded" in preview.message

    assert page.confirm() == "change-result"
    result = page.result()
    assert result.item_id == target["id"]
    assert result.total == "₹4,100.00"
    assert result.action == "REFUNDED"
    assert result.balance == BALANCE - ORIGINAL_FARE + 900

    with allure.step("API agrees: booking moved, difference refunded"):
        api_booking = assert_status(agent.client.get_booking(booking["id"]), 200)
        assert api_booking["item_id"] == target["id"]
        assert api_booking["total_amount"] == 4100
        assert assert_status(agent.client.wallet(), 200)["balance"] == result.balance


@pytest.mark.negative
@pytest.mark.parametrize("case", ["in the past", "after the return", "before the outbound"])
def test_invalid_new_date_is_rejected_before_any_search(signed_in, trip, flight_factory, case):
    agent, flight, outbound = trip
    return_day = TRAVEL_DAY + timedelta(days=5)
    back = flight_factory(
        route=(flight["destination"], flight["origin"]), depart_at=at_local(return_day, "18:00")
    )
    inbound = book(agent, back)

    if case == "in the past":
        booking, new_day, expected = outbound, ist_today() - timedelta(days=1), "is in the past"
    elif case == "after the return":
        booking, new_day = outbound, TRAVEL_DAY + timedelta(days=6)
        expected = f"after the return flight on {return_day.isoformat()}"
    else:
        booking, new_day = inbound, TRAVEL_DAY - timedelta(days=1)
        expected = f"before the outbound flight on {TRAVEL_DAY.isoformat()}"

    page = open_change_date(signed_in, agent, booking["id"])
    assert page.search(new_day) == "change-date-error"
    assert expected in page.date_error()
    assert not page.has_options()

    with allure.step("API agrees: nothing changed"):
        api_booking = assert_status(agent.client.get_booking(booking["id"]), 200)
        assert api_booking["item_id"] == booking["item_id"]
        assert api_booking["modification_count"] == 0
        assert assert_status(agent.client.wallet(), 200)["balance"] == BALANCE - 2 * ORIGINAL_FARE
