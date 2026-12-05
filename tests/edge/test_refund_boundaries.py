"""Refund policy boundaries, tested to the second with the X-Mock-Now clock.

Policy (docs/DECISIONS.md D5): 100% when strictly more than 72h remain; 50% from 24h up to
and including 72h; 0% below 24h.
"""

from datetime import timedelta

import allure
import pytest

from tests.core.actors import BookedTrip
from tests.core.assertions import assert_error, assert_money, assert_status
from tests.core.timeutil import utc
from tests.data.factories import flight_booking

pytestmark = [
    pytest.mark.edge,
    pytest.mark.api,
    pytest.mark.regression,
    allure.feature("Cancellation"),
    allure.story("Refund boundaries"),
]

H = timedelta(hours=1)
S = timedelta(seconds=1)

BOUNDARIES = [
    pytest.param(72 * H + S, 100, id="72h-plus-1s"),
    pytest.param(72 * H, 50, id="exactly-72h", marks=pytest.mark.catches("BUG-02")),
    pytest.param(72 * H - S, 50, id="72h-minus-1s"),
    pytest.param(71 * H + 59 * 60 * S, 50, id="71h59m"),
    pytest.param(24 * H + S, 50, id="24h-plus-1s"),
    pytest.param(24 * H, 50, id="exactly-24h", marks=pytest.mark.catches("BUG-02")),
    pytest.param(24 * H - S, 0, id="23h59m59s"),
    pytest.param(S, 0, id="1s-before-departure"),
]


def departure(trip: BookedTrip):
    return utc(trip.booking["travel_start"])


@pytest.mark.parametrize(("remaining", "percentage"), BOUNDARIES)
def test_refund_preview_at_boundary(
    booked_flight: BookedTrip, remaining: timedelta, percentage: int
) -> None:
    at = departure(booked_flight) - remaining
    preview = assert_status(
        booked_flight.agent.client.refund_preview(booked_flight.booking["id"], at=at), 200
    )
    assert preview["refund_percentage"] == percentage


@pytest.mark.parametrize(("remaining", "percentage"), BOUNDARIES)
def test_cancellation_refund_at_boundary(
    booked_flight: BookedTrip, remaining: timedelta, percentage: int
) -> None:
    agent, booking = booked_flight.agent, booked_flight.booking
    at = departure(booked_flight) - remaining
    cancelled = assert_status(agent.client.cancel(booking["id"], at=at), 200)
    expected = booking["total_amount"] * percentage / 100
    assert_money(cancelled["refund_amount"], expected)
    assert_money(
        assert_status(agent.client.wallet(), 200)["balance"],
        agent.initial_balance - booking["total_amount"] + expected,
    )


@pytest.mark.negative
def test_cancel_at_exact_departure_is_too_late(booked_flight: BookedTrip) -> None:
    response = booked_flight.agent.client.cancel(
        booked_flight.booking["id"], at=departure(booked_flight)
    )
    assert_error(response, 422, "TRAVEL_STARTED")


def test_odd_amount_refund_rounds_half_up(agent, flight_factory) -> None:
    flight = flight_factory(price=1234.57)
    booking = assert_status(agent.client.create_booking(flight_booking(flight)), 201)
    at = utc(booking["travel_start"]) - 48 * H
    cancelled = assert_status(agent.client.cancel(booking["id"], at=at), 200)
    assert cancelled["refund_amount"] == 617.29  # 617.285 rounds half up
