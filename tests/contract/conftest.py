import pytest

from tests.core.actors import BookedTrip
from tests.core.assertions import assert_status


@pytest.fixture
def cancelled_trip(booked_flight: BookedTrip) -> BookedTrip:
    client = booked_flight.agent.client
    cancelled = assert_status(client.cancel(booked_flight.booking["id"]), 200)
    return BookedTrip(booked_flight.agent, booked_flight.item, cancelled)
