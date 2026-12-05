"""Provider contracts for booking-service: every response the portal and partners consume."""

from datetime import timedelta

import allure
import pytest

from tests.core.actors import Agent, BookedTrip
from tests.core.assertions import assert_status
from tests.core.schema import assert_matches_schema
from tests.core.timeutil import ist_today
from tests.data.factories import agent_payload

pytestmark = [
    pytest.mark.contract,
    pytest.mark.api,
    allure.feature("Contracts"),
    allure.story("booking-service"),
]


def test_login(booking_api, agent: Agent) -> None:
    assert_matches_schema(
        assert_status(booking_api.login(agent.email, agent.password), 200), "booking_token"
    )


def test_me(agent: Agent) -> None:
    assert_matches_schema(assert_status(agent.client.me(), 200), "booking_agent")


def test_admin_create_agent(booking_api) -> None:
    body = assert_status(booking_api.create_agent(agent_payload()), 201)
    assert_matches_schema(body, "booking_agent_created")


def test_flight_search_with_return(demo_agent_client) -> None:
    day = ist_today() + timedelta(days=6)
    response = demo_agent_client.search_flights(
        origin="DEL",
        destination="BOM",
        departure_date=day.isoformat(),
        return_date=(day + timedelta(days=2)).isoformat(),
    )
    body = assert_status(response, 200)
    assert body["items"] and body["return_flights"]
    assert_matches_schema(body, "booking_flight_search")


def test_hotel_search(demo_agent_client) -> None:
    day = ist_today() + timedelta(days=6)
    response = demo_agent_client.search_hotels(
        city="BKK", check_in=day.isoformat(), check_out=(day + timedelta(days=2)).isoformat()
    )
    assert_matches_schema(assert_status(response, 200), "booking_hotel_search")


def test_booking_and_get(booked_flight: BookedTrip) -> None:
    assert_matches_schema(booked_flight.booking, "booking_booking")
    fetched = booked_flight.agent.client.get_booking(booked_flight.booking["id"])
    assert_matches_schema(assert_status(fetched, 200), "booking_booking")


def test_cancelled_booking(cancelled_trip: BookedTrip) -> None:
    assert_matches_schema(cancelled_trip.booking, "booking_booking")


def test_history(booked_flight: BookedTrip) -> None:
    body = assert_status(booked_flight.agent.client.list_bookings(), 200)
    assert_matches_schema(body, "booking_booking_page")


def test_refund_preview(booked_flight: BookedTrip) -> None:
    body = booked_flight.agent.client.refund_preview(booked_flight.booking["id"])
    assert_matches_schema(assert_status(body, 200), "booking_refund_preview")


def test_wallet_views(booked_flight: BookedTrip) -> None:
    client = booked_flight.agent.client
    assert_matches_schema(assert_status(client.wallet(), 200), "booking_wallet")
    assert_matches_schema(assert_status(client.transactions(), 200), "booking_transactions")
