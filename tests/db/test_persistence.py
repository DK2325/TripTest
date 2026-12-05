"""After each API action, verify what each service actually wrote to its own database."""

from datetime import timedelta
from decimal import Decimal

import allure
import pytest

from tests.core.actors import Agent, BookedTrip
from tests.core.assertions import assert_error, assert_status, money, present
from tests.core.db import Database
from tests.core.timeutil import ist_today, utc
from tests.data.factories import flight_booking, hotel_booking, idempotency_key

pytestmark = [pytest.mark.db, pytest.mark.regression, allure.feature("Data integrity")]


def seats_in_db(db: Database, flight_id: str) -> int:
    return present(db.flight(flight_id), f"flight row {flight_id}")["seats_available"]


@allure.story("Booking rows")
def test_confirmed_booking_row(db: Database, booked_flight: BookedTrip) -> None:
    booking = booked_flight.booking
    row = present(db.booking(booking["id"]), f"booking row {booking['id']}")
    assert row["agent_id"] == booked_flight.agent.id
    assert row["status"] == "CONFIRMED"
    assert row["type"] == "flight"
    assert row["item_id"] == booked_flight.item["id"]
    assert row["total_amount"] == money(booking["total_amount"])
    assert row["refund_amount"] is None
    assert row["cancelled_at"] is None
    assert row["idempotency_key"] is not None
    # stored as naive UTC, equal to the supplier's departure instant
    assert row["travel_start"].replace(tzinfo=None) == utc(booked_flight.item["depart_at"]).replace(
        tzinfo=None
    )


@allure.story("Passenger rows")
def test_passenger_rows_match_request(db: Database, agent: Agent, flight_factory) -> None:
    flight = flight_factory(international=True, destination_tz="Asia/Dubai")
    body = flight_booking(flight, adults=2, children=1, infants=1)
    booking = assert_status(agent.client.create_booking(body), 201)

    rows = db.passengers(booking["id"])
    assert [r["pax_type"] for r in rows] == ["adult", "adult", "child", "infant"]
    for sent, stored in zip(body["passengers"], rows, strict=True):
        assert stored["first_name"] == sent["first_name"]
        assert stored["last_name"] == sent["last_name"]
        assert stored["date_of_birth"].isoformat() == sent["date_of_birth"]
        assert stored["passport_number"] == sent["passport_number"]
        assert stored["nationality"] == "IN"


@allure.story("Ledger rows")
def test_booking_writes_exactly_one_debit(db: Database, booked_flight: BookedTrip) -> None:
    agent, booking = booked_flight.agent, booked_flight.booking
    entries = db.ledger(agent.id, booking["id"])
    assert [(e["type"], e["amount"]) for e in entries] == [
        ("DEBIT", money(booking["total_amount"]))
    ]
    expected_balance = money(agent.initial_balance) - money(booking["total_amount"])
    assert entries[0]["balance_after"] == expected_balance
    assert db.wallet_balance(agent.id) == expected_balance


@allure.story("Inventory rows")
def test_booking_decrements_supplier_seats(db: Database, agent: Agent, flight_factory) -> None:
    flight = flight_factory(seats=10)
    assert_status(agent.client.create_booking(flight_booking(flight, adults=2, infants=1)), 201)
    assert seats_in_db(db, flight["id"]) == 8  # infants take no seat


@allure.story("Cancellation rows")
def test_cancellation_updates_all_three_databases(db: Database, booked_flight: BookedTrip) -> None:
    agent, booking = booked_flight.agent, booked_flight.booking
    at = utc(booking["travel_start"]) - timedelta(hours=48)
    assert_status(agent.client.cancel(booking["id"], at=at), 200)

    row = present(db.booking(booking["id"]), f"booking row {booking['id']}")
    assert row["status"] == "CANCELLED"
    assert row["refund_amount"] == money(booking["total_amount"]) / 2
    assert row["cancelled_at"] is not None

    entries = db.ledger(agent.id, booking["id"])
    assert [e["type"] for e in entries] == ["DEBIT", "REFUND"]
    assert entries[1]["reference"] == f"{booking['id']}:CANCEL"
    assert entries[1]["amount"] == money(booking["total_amount"]) / 2
    assert seats_in_db(db, booking["item_id"]) == 20


@allure.story("Failed bookings leave no trace")
@pytest.mark.negative
def test_payment_failure_persists_nothing(db: Database, agent_factory, flight_factory) -> None:
    agent = agent_factory(balance=100)
    flight = flight_factory(seats=3, price=5000)
    assert_error(agent.client.create_booking(flight_booking(flight)), 402, "INSUFFICIENT_FUNDS")

    assert db.bookings_for_agent(agent.id) == []
    assert [e["type"] for e in db.ledger(agent.id)] == ["TOPUP"]
    assert db.wallet_balance(agent.id) == Decimal("100.00")
    assert seats_in_db(db, flight["id"]) == 3


@allure.story("Failed bookings leave no trace")
@pytest.mark.negative
def test_fare_change_persists_nothing(
    db: Database, agent: Agent, flight: dict, supplier_behaviour
) -> None:
    supplier_behaviour("price_changed", flight["id"])
    assert_error(agent.client.create_booking(flight_booking(flight)), 409, "FARE_CHANGED")
    assert db.bookings_for_agent(agent.id) == []
    assert len(db.ledger(agent.id)) == 1
    assert seats_in_db(db, flight["id"]) == 20


@allure.story("Idempotency rows")
def test_replay_does_not_create_a_second_row(db: Database, agent: Agent, flight: dict) -> None:
    key, body = idempotency_key(), flight_booking(flight)
    first = assert_status(agent.client.create_booking(body, key=key), 201)
    assert_status(agent.client.create_booking(body, key=key), 200)
    rows = db.bookings_for_agent(agent.id)
    assert [r["id"] for r in rows] == [first["id"]]
    assert rows[0]["idempotency_key"] == key
    assert [e["type"] for e in db.ledger(agent.id, first["id"])] == ["DEBIT"]


@allure.story("Booking rows")
def test_hotel_booking_rows(db: Database, agent: Agent, hotel_factory) -> None:
    hotel = hotel_factory(rooms=4, price_per_night=3000)
    check_in = ist_today() + timedelta(days=12)
    booking = assert_status(
        agent.client.create_booking(hotel_booking(hotel, check_in, nights=2, rooms=2, guests=2)),
        201,
    )
    row = present(db.booking(booking["id"]), f"booking row {booking['id']}")
    assert (row["type"], row["quantity"], row["total_amount"]) == ("hotel", 2, Decimal("12000.00"))
    assert row["details"]["hotel_name"] == hotel["name"]  # JSON column
    assert len(db.passengers(booking["id"])) == 2
    rooms = db.one(
        "supplier_db", "SELECT rooms_available FROM hotels WHERE id = %s", (hotel["id"],)
    )
    assert rooms["rooms_available"] == 2
