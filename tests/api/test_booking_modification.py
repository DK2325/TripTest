"""Acceptance tests for docs/acceptance/booking_modification.md (AC-01..AC-14).

Written before the feature existed (TDD red step). Each test names its scenario.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import allure
import pytest

from tests.core.actors import Agent, BookedTrip
from tests.core.assertions import assert_error, assert_money, assert_status, first
from tests.core.schema import assert_matches_schema
from tests.core.timeutil import ist_today, utc
from tests.data.factories import flight_booking, hotel_booking, passenger

pytestmark = [
    pytest.mark.api,
    pytest.mark.regression,
    pytest.mark.sprint,
    allure.feature("Booking modification"),
]

ORIGINAL_FARE = 5000.0  # booked_flight fixture default


@dataclass
class Move:
    """A booked trip plus a same-route flight a few days later to move it to."""

    trip: BookedTrip
    target: dict[str, Any]

    @property
    def agent(self) -> Agent:
        return self.trip.agent

    @property
    def booking_id(self) -> str:
        return self.trip.booking["id"]

    def submit(self, price: float | None = None, **kwargs: Any):
        unit = self.target["price"] if price is None else price
        return self.agent.client.modify_travel_date(
            self.booking_id, self.target["id"], unit, **kwargs
        )


@pytest.fixture
def same_route(flight_factory) -> Callable[..., dict[str, Any]]:
    def make(trip: BookedTrip, days_later: int = 3, **fields: Any) -> dict[str, Any]:
        item = trip.item
        departure = utc(item["depart_at"]) + timedelta(days=days_later)
        return flight_factory(
            route=(item["origin"], item["destination"]), depart_at=departure, **fields
        )

    return make


@pytest.fixture
def move_to(booked_flight: BookedTrip, same_route) -> Callable[..., Move]:
    def make(price: float, **fields: Any) -> Move:
        return Move(booked_flight, same_route(booked_flight, price=price, **fields))

    return make


def wallet_balance(agent: Agent) -> float:
    return assert_status(agent.client.wallet(), 200)["balance"]


def transactions(agent: Agent) -> list[dict[str, Any]]:
    return assert_status(agent.client.transactions(), 200)["items"]


def latest_transaction(agent: Agent) -> dict[str, Any]:
    return first(transactions(agent), f"wallet transaction for agent {agent.id}")


def seats(supplier_api, item_id: str) -> int:
    return assert_status(supplier_api.get_item(item_id), 200)["seats_available"]


def assert_unchanged(move: Move, supplier_api, balance: float) -> None:
    with allure.step("booking, wallet and seats are unchanged"):
        booking = assert_status(move.agent.client.get_booking(move.booking_id), 200)
        assert booking["item_id"] == move.trip.booking["item_id"]
        assert booking["total_amount"] == move.trip.booking["total_amount"]
        assert booking["modification_count"] == 0
        assert_money(wallet_balance(move.agent), balance)
        assert seats(supplier_api, move.target["id"]) == move.target["seats_available"]


# --------------------------------------------------------------------- money


@allure.story("AC-01 higher fare is charged")
@allure.severity(allure.severity_level.CRITICAL)
def test_higher_fare_charges_the_difference(move_to, supplier_api) -> None:
    move = move_to(price=6200)
    before = wallet_balance(move.agent)

    result = assert_status(move.submit(), 200)

    assert_matches_schema(result, "booking_modification")
    assert result["previous_item_id"] == move.trip.item["id"]
    assert_money(result["previous_total"], ORIGINAL_FARE)
    assert_money(result["new_total"], 6200)
    assert_money(result["fare_difference"], 1200)
    assert result["wallet_action"] == "CHARGED"
    booking = result["booking"]
    assert booking["item_id"] == move.target["id"]
    assert utc(booking["travel_start"]) == utc(move.target["depart_at"])
    assert booking["modification_count"] == 1
    assert_money(wallet_balance(move.agent), before - 1200)
    debit = latest_transaction(move.agent)
    assert (debit["type"], debit["reference"]) == ("DEBIT", f"{move.booking_id}:MOD1")
    assert_money(debit["amount"], 1200)
    assert seats(supplier_api, move.target["id"]) == move.target["seats_available"] - 1
    assert seats(supplier_api, move.trip.item["id"]) == move.trip.item["seats_available"]


@allure.story("AC-02 lower fare is refunded")
def test_lower_fare_refunds_the_difference(move_to) -> None:
    move = move_to(price=4100)
    before = wallet_balance(move.agent)

    result = assert_status(move.submit(), 200)

    assert_money(result["fare_difference"], -900)
    assert result["wallet_action"] == "REFUNDED"
    assert_money(wallet_balance(move.agent), before + 900)
    refund = latest_transaction(move.agent)
    assert (refund["type"], refund["reference"]) == ("REFUND", f"{move.booking_id}:MOD1")


@allure.story("AC-03 same fare moves no money")
def test_same_fare_moves_no_money(move_to) -> None:
    move = move_to(price=ORIGINAL_FARE)
    before = len(transactions(move.agent))

    result = assert_status(move.submit(), 200)

    assert result["wallet_action"] == "NONE"
    assert result["fare_difference"] == 0
    assert result["booking"]["modification_count"] == 1
    assert len(transactions(move.agent)) == before


@allure.story("R6 pricing with infants")
def test_new_total_includes_infant_fare(agent: Agent, flight_factory, same_route) -> None:
    flight = flight_factory(price=5000)
    booking = assert_status(
        agent.client.create_booking(flight_booking(flight, adults=2, infants=1)), 201
    )
    trip = BookedTrip(agent, flight, booking)
    target = same_route(trip, price=6000)
    result = assert_status(agent.client.modify_travel_date(booking["id"], target["id"], 6000), 200)
    assert_money(result["new_total"], 6000 * 2 + 600)
    assert_money(result["fare_difference"], (6000 * 2 + 600) - (5000 * 2 + 500))


# --------------------------------------------------------------------- nothing changes on failure


@allure.story("AC-04 fare changed since search")
@pytest.mark.negative
def test_fare_change_on_new_flight_is_reported(move_to, supplier_api, supplier_behaviour) -> None:
    move = move_to(price=6000)
    supplier_behaviour("price_changed", move.target["id"])
    before = wallet_balance(move.agent)

    error = assert_error(move.submit(), 409, "FARE_CHANGED")

    assert error["details"]["current_unit_price"] == 6720.0
    assert error["details"]["new_total"] == 6720.0
    assert error["details"]["fare_difference"] == 1720.0
    supplier_api.clear_behaviour(move.target["id"])
    assert_unchanged(move, supplier_api, before)


@allure.story("AC-05 not enough money for the difference")
@pytest.mark.negative
def test_insufficient_funds_leaves_booking_untouched(
    agent_factory, flight_factory, same_route, supplier_api
) -> None:
    agent = agent_factory(balance=ORIGINAL_FARE)
    flight = flight_factory(price=ORIGINAL_FARE)
    booking = assert_status(agent.client.create_booking(flight_booking(flight)), 201)
    trip = BookedTrip(agent, flight, booking)
    move = Move(trip, same_route(trip, price=6200))

    assert_error(move.submit(), 402, "INSUFFICIENT_FUNDS")

    assert_unchanged(move, supplier_api, 0)


@allure.story("AC-06 new flight sold out")
@pytest.mark.negative
def test_sold_out_target(booked_flight, same_route, agent_factory, supplier_api) -> None:
    target = same_route(booked_flight, seats=1, price=ORIGINAL_FARE)
    assert_status(agent_factory().client.create_booking(flight_booking(target)), 201)
    move = Move(booked_flight, {**target, "seats_available": 0})
    before = wallet_balance(move.agent)

    assert_error(move.submit(), 409, "SOLD_OUT")

    assert_unchanged(move, supplier_api, before)


@allure.story("AC-14 supplier failure")
@pytest.mark.negative
def test_supplier_error_leaves_booking_untouched(move_to, supplier_api, supplier_behaviour):
    move = move_to(price=6000)
    supplier_behaviour("error_500", move.target["id"])
    before = wallet_balance(move.agent)

    assert_error(move.submit(), 502, "SUPPLIER_ERROR")

    supplier_api.clear_behaviour(move.target["id"])
    assert_unchanged(move, supplier_api, before)


# --------------------------------------------------------------------- rules


@allure.story("AC-07 change window")
@pytest.mark.edge
@pytest.mark.parametrize(
    ("before_departure", "allowed"),
    [
        pytest.param(timedelta(hours=24), True, id="exactly-24h"),
        pytest.param(timedelta(hours=24) - timedelta(seconds=1), False, id="23h59m59s"),
    ],
)
def test_change_window_closes_24h_before_departure(
    move_to, before_departure: timedelta, allowed: bool
) -> None:
    move = move_to(price=ORIGINAL_FARE)
    at = utc(move.trip.booking["travel_start"]) - before_departure
    response = move.submit(at=at)
    if allowed:
        assert_status(response, 200)
    else:
        assert_error(response, 422, "MODIFICATION_WINDOW_CLOSED")


@allure.story("AC-08 different route")
@pytest.mark.negative
def test_different_route_is_rejected(booked_flight: BookedTrip, flight_factory) -> None:
    other = flight_factory(price=ORIGINAL_FARE)  # unique random route
    response = booked_flight.agent.client.modify_travel_date(
        booked_flight.booking["id"], other["id"], other["price"]
    )
    error = assert_error(response, 422, "VALIDATION_ERROR")
    assert error["details"][0]["field"] == "new_item_id"


@allure.story("R4 target already departed")
@pytest.mark.negative
def test_target_that_has_departed_is_rejected(booked_flight: BookedTrip, same_route) -> None:
    target = same_route(booked_flight, days_later=-8)  # 2 days from now
    at = utc(target["depart_at"]) + timedelta(hours=1)  # agent clock: after it left
    response = booked_flight.agent.client.modify_travel_date(
        booked_flight.booking["id"], target["id"], target["price"], at=at
    )
    error = assert_error(response, 422, "VALIDATION_ERROR")
    assert error["details"][0]["field"] == "new_item_id"


def second_birthday_between(first: date, later: date) -> date:
    """A date of birth whose 2nd birthday falls after `first` and on or before `later`."""
    birthday = first + timedelta(days=1)
    assert birthday <= later
    return birthday.replace(year=birthday.year - 2)


@allure.story("AC-09 infant ages out on the new date")
@pytest.mark.negative
@pytest.mark.edge
def test_infant_who_turns_two_before_new_date(agent: Agent, flight_factory, same_route) -> None:
    flight = flight_factory(price=ORIGINAL_FARE)
    old_date = utc(flight["depart_at"]).date()
    dob = second_birthday_between(old_date, old_date + timedelta(days=3))
    pax = [
        passenger("adult", old_date),
        passenger("infant", old_date, date_of_birth=dob.isoformat()),
    ]
    booking = assert_status(
        agent.client.create_booking(flight_booking(flight, passengers=pax)), 201
    )
    target = same_route(BookedTrip(agent, flight, booking), days_later=3)

    response = agent.client.modify_travel_date(booking["id"], target["id"], target["price"])

    error = assert_error(response, 422, "VALIDATION_ERROR")
    assert "child" in error["message"]


@allure.story("AC-10 not the agent's booking")
@pytest.mark.negative
def test_other_agent_cannot_modify(move_to, agent_factory) -> None:
    move = move_to(price=4000)
    intruder = agent_factory()
    response = intruder.client.modify_travel_date(move.booking_id, move.target["id"], 4000)
    assert_error(response, 404, "BOOKING_NOT_FOUND")
    owner_view = assert_status(move.agent.client.get_booking(move.booking_id), 200)
    assert owner_view["item_id"] == move.trip.item["id"]


@allure.story("AC-11 cancelled booking")
@pytest.mark.negative
def test_cancelled_booking_cannot_be_modified(move_to) -> None:
    move = move_to(price=ORIGINAL_FARE)
    assert_status(move.agent.client.cancel(move.booking_id), 200)
    assert_error(move.submit(), 409, "ALREADY_CANCELLED")


@allure.story("AC-11 hotel booking")
@pytest.mark.negative
def test_hotel_booking_cannot_be_modified(agent: Agent, hotel_factory, flight) -> None:
    hotel = hotel_factory()
    body = hotel_booking(hotel, ist_today() + timedelta(days=10), nights=2)
    booking = assert_status(agent.client.create_booking(body), 201)
    response = agent.client.modify_travel_date(booking["id"], flight["id"], flight["price"])
    assert_error(response, 422, "MODIFICATION_NOT_SUPPORTED")


@allure.story("AC-12 retry is safe")
@allure.severity(allure.severity_level.CRITICAL)
def test_repeated_request_charges_once(move_to) -> None:
    move = move_to(price=6200)
    before = wallet_balance(move.agent)

    first = assert_status(move.submit(), 200)
    retry = assert_status(move.submit(), 200)

    assert first["wallet_action"] == "CHARGED"
    assert retry["wallet_action"] == "NONE"
    assert retry["booking"]["modification_count"] == 1
    assert_money(wallet_balance(move.agent), before - 1200)
    debits = [t for t in transactions(move.agent) if t["type"] == "DEBIT"]
    assert len(debits) == 2  # original booking + one difference


@allure.story("Repeat changes")
def test_second_change_uses_next_reference(booked_flight: BookedTrip, same_route) -> None:
    agent, booking_id = booked_flight.agent, booked_flight.booking["id"]
    first = same_route(booked_flight, days_later=2, price=5500)
    second = same_route(booked_flight, days_later=4, price=6000)
    assert_status(agent.client.modify_travel_date(booking_id, first["id"], 5500), 200)
    result = assert_status(agent.client.modify_travel_date(booking_id, second["id"], 6000), 200)
    assert result["booking"]["modification_count"] == 2
    assert_money(result["fare_difference"], 500)
    assert latest_transaction(agent)["reference"] == f"{booking_id}:MOD2"


@allure.story("AC-13 cancel after a change")
def test_cancel_after_change_refunds_new_total(move_to) -> None:
    move = move_to(price=6200)
    assert_status(move.submit(), 200)
    balance = wallet_balance(move.agent)

    cancelled = assert_status(move.agent.client.cancel(move.booking_id), 200)

    assert_money(cancelled["refund_amount"], 6200)
    assert_money(wallet_balance(move.agent), balance + 6200)
