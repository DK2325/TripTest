"""Unit tests for travel-date changes (docs/acceptance/booking_modification.md, R3 and R5-R11).

Written before the feature existed (TDD red step). Supplier and wallet are autospec mocks, so
these tests pin down *which* calls happen, in *what* order, and which never happen on failure.
"""

from datetime import datetime, timedelta
from typing import Any

import allure
import pytest

from booking_service.clients import SupplierQuote
from booking_service.models import Booking
from booking_service.schemas import TravelDateChange
from common.clock import as_utc
from common.errors import APIError
from tests.data.mock_data import load_mock
from tests.unit.conftest import AGENT, NOW, Harness, flight_request

pytestmark = [pytest.mark.unit, pytest.mark.sprint, allure.feature("Booking modification (unit)")]

OLD_ITEM = "FL-TF4F5066818"
NEW_ITEM = "FL-TARGET0001"
FARE = 13200.0


def target_quote(price: float = 15000.0, days_later: int = 3, **item: Any) -> SupplierQuote:
    data = load_mock("supplier_quote_ok")
    shift = timedelta(days=days_later)
    data["item"].update(
        id=NEW_ITEM,
        price=price,
        depart_at=(as_utc_iso(data["item"]["depart_at"]) + shift).isoformat(),
        arrive_at=(as_utc_iso(data["item"]["arrive_at"]) + shift).isoformat(),
        **item,
    )
    data.update(item_id=NEW_ITEM, unit_price=price)
    return SupplierQuote.model_validate(data)


def as_utc_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@pytest.fixture
def booked(harness: Harness) -> Booking:
    booking, _ = harness.service.create(AGENT, flight_request(), "unit-mod-key-1", NOW)
    for mock in (harness.supplier, harness.wallet):
        mock.reset_mock()
    return booking


def change(harness: Harness, booking: Booking, price: float, now=NOW, item_id: str = NEW_ITEM):
    request = TravelDateChange(new_item_id=item_id, expected_unit_price=price)
    return harness.service.modify_travel_date(AGENT, booking.id, request, now)


def error_of(excinfo: pytest.ExceptionInfo[APIError]) -> tuple[int, str]:
    return excinfo.value.status, excinfo.value.code


# --------------------------------------------------------------------- happy paths


@allure.story("R7 higher fare")
def test_higher_fare_reserves_then_debits_then_releases(harness: Harness, booked, mocker):
    harness.supplier.quote.return_value = target_quote(15000.0)
    calls = mocker.Mock()
    calls.attach_mock(harness.supplier.reserve, "reserve")
    calls.attach_mock(harness.wallet.debit, "debit")
    calls.attach_mock(harness.supplier.release, "release")

    result = change(harness, booked, 15000.0)

    assert [c[0] for c in calls.mock_calls] == ["reserve", "debit", "release"]
    harness.supplier.reserve.assert_called_once_with(NEW_ITEM, 1, booked.id)
    harness.wallet.debit.assert_called_once_with(
        AGENT,
        1800.0,
        reference=f"{booked.id}:MOD1",
        booking_ref=booked.id,
        description=f"Fare difference for {booked.id} date change",
    )
    harness.supplier.release.assert_called_once_with(OLD_ITEM, 1, booked.id)
    assert result.wallet_action == "CHARGED"
    assert float(result.fare_difference) == 1800.0
    assert result.booking.item_id == NEW_ITEM
    assert result.booking.modification_count == 1
    assert float(result.booking.total_amount) == 15000.0


@allure.story("R7 lower fare")
def test_lower_fare_refunds_the_difference(harness: Harness, booked) -> None:
    harness.supplier.quote.return_value = target_quote(12000.0)
    result = change(harness, booked, 12000.0)
    harness.wallet.debit.assert_not_called()
    harness.wallet.refund.assert_called_once_with(
        AGENT,
        1200.0,
        reference=f"{booked.id}:MOD1",
        booking_ref=booked.id,
        description=f"Fare difference for {booked.id} date change",
    )
    assert result.wallet_action == "REFUNDED"
    assert float(result.fare_difference) == -1200.0


@allure.story("R7 same fare")
def test_same_fare_moves_no_money(harness: Harness, booked) -> None:
    harness.supplier.quote.return_value = target_quote(FARE)
    result = change(harness, booked, FARE)
    harness.wallet.debit.assert_not_called()
    harness.wallet.refund.assert_not_called()
    assert result.wallet_action == "NONE"


@allure.story("R11 no-op")
def test_moving_to_the_current_flight_is_a_no_op(harness: Harness, booked) -> None:
    result = change(harness, booked, FARE, item_id=OLD_ITEM)
    assert result.wallet_action == "NONE"
    assert result.booking.modification_count == 0
    harness.supplier.reserve.assert_not_called()
    harness.wallet.debit.assert_not_called()


@allure.story("Itinerary")
def test_booking_itinerary_follows_the_new_flight(harness: Harness, booked) -> None:
    quote = target_quote(FARE)
    harness.supplier.quote.return_value = quote
    result = change(harness, booked, FARE)
    assert as_utc(result.booking.travel_start) == quote.item.depart_at
    assert result.booking.details["departure_local"].startswith("2027-01-18T22:30")
    assert result.previous_item_id == OLD_ITEM


# --------------------------------------------------------------------- failures: no side effects


@allure.story("R5 fare changed")
def test_fare_change_stops_before_reserving(harness: Harness, booked) -> None:
    harness.supplier.quote.return_value = target_quote(16000.0)
    with pytest.raises(APIError) as excinfo:
        change(harness, booked, 15000.0)
    assert error_of(excinfo) == (409, "FARE_CHANGED")
    assert excinfo.value.details["fare_difference"] == 2800.0
    harness.supplier.reserve.assert_not_called()
    assert booked.item_id == OLD_ITEM


@allure.story("R8 payment fails")
def test_payment_failure_releases_new_seats_and_keeps_booking(harness: Harness, booked) -> None:
    harness.supplier.quote.return_value = target_quote(15000.0)
    harness.wallet.debit.side_effect = APIError(402, "INSUFFICIENT_FUNDS", "low balance")
    with pytest.raises(APIError) as excinfo:
        change(harness, booked, 15000.0)
    assert error_of(excinfo) == (402, "INSUFFICIENT_FUNDS")
    harness.supplier.release.assert_called_once_with(NEW_ITEM, 1, booked.id)
    stored = harness.repo.rows[booked.id]
    assert (stored.item_id, float(stored.total_amount)) == (OLD_ITEM, FARE)
    assert stored.modification_count == 0


@allure.story("R8 reserve fails")
def test_sold_out_target_moves_no_money(harness: Harness, booked) -> None:
    harness.supplier.quote.return_value = target_quote(15000.0)
    harness.supplier.reserve.side_effect = APIError(409, "SOLD_OUT", "gone")
    with pytest.raises(APIError):
        change(harness, booked, 15000.0)
    harness.wallet.debit.assert_not_called()
    harness.supplier.release.assert_not_called()


@allure.story("R3 change window")
@pytest.mark.parametrize(
    ("before", "allowed"),
    [(timedelta(hours=24), True), (timedelta(hours=24) - timedelta(microseconds=1), False)],
)
def test_change_window(harness: Harness, booked, before: timedelta, allowed: bool) -> None:
    harness.supplier.quote.return_value = target_quote(FARE)
    now = as_utc(booked.travel_start) - before
    if allowed:
        change(harness, booked, FARE, now=now)
    else:
        with pytest.raises(APIError) as excinfo:
            change(harness, booked, FARE, now=now)
        assert error_of(excinfo) == (422, "MODIFICATION_WINDOW_CLOSED")
        harness.supplier.quote.assert_not_called()


@allure.story("R4 same route")
def test_different_route_is_rejected(harness: Harness, booked) -> None:
    harness.supplier.quote.return_value = target_quote(FARE, destination="SIN")
    with pytest.raises(APIError) as excinfo:
        change(harness, booked, FARE)
    assert error_of(excinfo) == (422, "VALIDATION_ERROR")
    assert excinfo.value.details[0]["field"] == "new_item_id"
    harness.supplier.reserve.assert_not_called()


@allure.story("R4 departed")
def test_departed_target_is_rejected(harness: Harness, booked) -> None:
    harness.supplier.quote.return_value = target_quote(FARE, days_later=-5)
    with pytest.raises(APIError) as excinfo:
        change(harness, booked, FARE, now=NOW + timedelta(days=1))
    assert error_of(excinfo) == (422, "VALIDATION_ERROR")


@allure.story("R2 status")
def test_cancelled_booking_cannot_change(harness: Harness, booked) -> None:
    harness.service.cancel(AGENT, booked.id, NOW)
    with pytest.raises(APIError) as excinfo:
        change(harness, booked, FARE)
    assert error_of(excinfo) == (409, "ALREADY_CANCELLED")


@allure.story("R12 ownership")
def test_other_agent_gets_not_found(harness: Harness, booked) -> None:
    request = TravelDateChange(new_item_id=NEW_ITEM, expected_unit_price=FARE)
    with pytest.raises(APIError) as excinfo:
        harness.service.modify_travel_date("AGOTHER", booked.id, request, NOW)
    assert error_of(excinfo) == (404, "BOOKING_NOT_FOUND")
