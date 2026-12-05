"""IDOR: booking ids are guessable (TC + 8 hex), so ownership must be enforced on every
route that takes one. Another agent's booking must look exactly like a missing one."""

import allure
import pytest

from tests.core.actors import BookedTrip
from tests.core.assertions import assert_error, assert_status

pytestmark = [
    pytest.mark.edge,
    pytest.mark.api,
    pytest.mark.regression,
    pytest.mark.negative,
    allure.feature("Access control"),
]


@pytest.fixture
def intruder(agent_factory):
    return agent_factory()


@allure.severity(allure.severity_level.BLOCKER)
@pytest.mark.catches("BUG-03")
def test_agent_cannot_read_another_agents_booking(booked_flight: BookedTrip, intruder) -> None:
    response = intruder.client.get_booking(booked_flight.booking["id"])
    error = assert_error(response, 404, "BOOKING_NOT_FOUND")
    assert booked_flight.agent.id not in str(error)
    assert "passport" not in response.text


@pytest.mark.catches("BUG-03")
def test_agent_cannot_preview_another_agents_refund(booked_flight: BookedTrip, intruder) -> None:
    response = intruder.client.refund_preview(booked_flight.booking["id"])
    assert_error(response, 404, "BOOKING_NOT_FOUND")


def test_agent_cannot_cancel_another_agents_booking(booked_flight: BookedTrip, intruder) -> None:
    assert_error(intruder.client.cancel(booked_flight.booking["id"]), 404, "BOOKING_NOT_FOUND")
    owner_view = assert_status(
        booked_flight.agent.client.get_booking(booked_flight.booking["id"]), 200
    )
    assert owner_view["status"] == "CONFIRMED"


@pytest.mark.catches("BUG-03")
def test_foreign_and_missing_ids_are_indistinguishable(booked_flight: BookedTrip, intruder) -> None:
    foreign = intruder.client.get_booking(booked_flight.booking["id"])
    missing = intruder.client.get_booking("TC00000000")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json()["error"]["code"] == missing.json()["error"]["code"]


def test_history_never_lists_other_agents(booked_flight: BookedTrip, intruder) -> None:
    assert assert_status(intruder.client.list_bookings(), 200)["items"] == []
