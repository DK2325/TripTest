from datetime import timedelta

import allure
import pytest

from tests.core.actors import BookedTrip
from tests.core.assertions import assert_error, assert_money, assert_status
from tests.core.timeutil import utc

pytestmark = [pytest.mark.api, pytest.mark.regression, allure.feature("Cancellation")]


def departure(trip: BookedTrip):
    return utc(trip.booking["travel_start"])


@allure.story("Refund preview")
@pytest.mark.parametrize(
    ("hours_before", "percentage"),
    [(200, 100), (48, 50), (10, 0)],
    ids=["well-ahead", "inside-72h", "inside-24h"],
)
def test_refund_preview_by_time_band(
    booked_flight: BookedTrip, hours_before: int, percentage: int
) -> None:
    at = departure(booked_flight) - timedelta(hours=hours_before)
    preview = assert_status(
        booked_flight.agent.client.refund_preview(booked_flight.booking["id"], at=at), 200
    )
    assert preview["refund_percentage"] == percentage
    assert preview["hours_before_travel"] == hours_before
    assert_money(preview["refund_amount"], booked_flight.booking["total_amount"] * percentage / 100)


@allure.story("Cancel")
@allure.severity(allure.severity_level.CRITICAL)
def test_cancel_refunds_wallet_and_releases_seat(booked_flight: BookedTrip, supplier_api) -> None:
    client, booking = booked_flight.agent.client, booked_flight.booking
    seats_before = assert_status(supplier_api.get_item(booking["item_id"]), 200)["seats_available"]

    cancelled = assert_status(client.cancel(booking["id"]), 200)

    assert cancelled["status"] == "CANCELLED"
    assert cancelled["cancelled_at"] is not None
    assert_money(cancelled["refund_amount"], booking["total_amount"])
    assert_money(
        assert_status(client.wallet(), 200)["balance"], booked_flight.agent.initial_balance
    )
    seats_after = assert_status(supplier_api.get_item(booking["item_id"]), 200)["seats_available"]
    assert seats_after == seats_before + booking["quantity"]


@allure.story("Cancel")
def test_half_refund_inside_72_hours(booked_flight: BookedTrip) -> None:
    client, booking = booked_flight.agent.client, booked_flight.booking
    at = departure(booked_flight) - timedelta(hours=30)
    cancelled = assert_status(client.cancel(booking["id"], at=at), 200)
    assert_money(cancelled["refund_amount"], booking["total_amount"] / 2)
    assert_money(
        assert_status(client.wallet(), 200)["balance"],
        booked_flight.agent.initial_balance - booking["total_amount"] / 2,
    )


@allure.story("Cancel")
def test_no_refund_inside_24_hours_and_no_refund_transaction(booked_flight: BookedTrip) -> None:
    client, booking = booked_flight.agent.client, booked_flight.booking
    at = departure(booked_flight) - timedelta(hours=3)
    cancelled = assert_status(client.cancel(booking["id"], at=at), 200)
    assert cancelled["refund_amount"] == 0
    types = [t["type"] for t in assert_status(client.transactions(), 200)["items"]]
    assert "REFUND" not in types


@allure.story("Cancel")
@pytest.mark.negative
def test_cannot_cancel_after_departure(booked_flight: BookedTrip) -> None:
    at = departure(booked_flight) + timedelta(minutes=1)
    response = booked_flight.agent.client.cancel(booked_flight.booking["id"], at=at)
    assert_error(response, 422, "TRAVEL_STARTED")


@allure.story("Cancel")
@pytest.mark.negative
def test_cannot_cancel_unknown_booking(booked_flight: BookedTrip) -> None:
    assert_error(booked_flight.agent.client.cancel("TC00000000"), 404, "BOOKING_NOT_FOUND")


@allure.story("Cancel")
@pytest.mark.negative
def test_refund_preview_of_cancelled_booking_is_409(booked_flight: BookedTrip) -> None:
    client, booking_id = booked_flight.agent.client, booked_flight.booking["id"]
    assert_status(client.cancel(booking_id), 200)
    assert_error(client.refund_preview(booking_id), 409, "ALREADY_CANCELLED")


@allure.story("Cancel")
@pytest.mark.negative
def test_cancel_requires_login(booking_api, booked_flight: BookedTrip) -> None:
    assert_error(booking_api.cancel(booked_flight.booking["id"]), 401, "UNAUTHORIZED")


@allure.story("Cancel")
@pytest.mark.negative
def test_invalid_mock_clock_header_is_rejected(booked_flight: BookedTrip) -> None:
    response = booked_flight.agent.client.get(
        f"/bookings/{booked_flight.booking['id']}/refund-preview",
        headers={"X-Mock-Now": "yesterday"},
    )
    assert_error(response, 400, "INVALID_MOCK_NOW")
