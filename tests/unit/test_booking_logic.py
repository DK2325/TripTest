"""BookingService orchestration with supplier and wallet clients mocked (Mockito-style:
stub return values, inject failures with side_effect, verify calls and their order)."""

from datetime import timedelta
from unittest.mock import call

import allure
import pytest

from booking_service.models import BookingStatus
from booking_service.repository import DuplicateIdempotencyKey
from common.clock import as_utc
from common.errors import APIError
from tests.unit.conftest import AGENT, NOW, Harness, flight_request, quote

pytestmark = [pytest.mark.unit, allure.feature("Booking logic (unit)")]

KEY = "unit-key-0001"
FARE = 13200.0  # supplier_quote_ok.json


def error_code(excinfo: pytest.ExceptionInfo[APIError]) -> str:
    return excinfo.value.code


# ----------------------------------------------------------------------------- create


@allure.story("Create")
def test_happy_path_calls_quote_reserve_debit_in_order(harness: Harness, mocker) -> None:
    order = mocker.Mock()
    order.attach_mock(harness.supplier.quote, "quote")
    order.attach_mock(harness.supplier.reserve, "reserve")
    order.attach_mock(harness.wallet.debit, "debit")

    booking, replayed = harness.service.create(AGENT, flight_request(adults=2), KEY, NOW)

    assert not replayed
    assert booking.status == BookingStatus.CONFIRMED
    assert float(booking.total_amount) == FARE * 2
    assert [c[0] for c in order.mock_calls] == ["quote", "reserve", "debit"]
    harness.supplier.quote.assert_called_once_with("FL-TF4F5066818", 2)
    harness.supplier.reserve.assert_called_once_with("FL-TF4F5066818", 2, booking.id)
    harness.wallet.debit.assert_called_once_with(
        AGENT,
        FARE * 2,
        reference=booking.id,
        booking_ref=booking.id,
        description=f"Booking {booking.id} (flight)",
    )


@allure.story("Create")
def test_infants_are_priced_at_ten_percent_and_take_no_seat(harness: Harness) -> None:
    booking, _ = harness.service.create(AGENT, flight_request(adults=1, infants=1), KEY, NOW)
    harness.supplier.quote.assert_called_once_with("FL-TF4F5066818", 1)
    assert float(booking.total_amount) == FARE + 1320.0


@allure.story("Fare change")
def test_fare_change_stops_before_any_side_effect(harness: Harness) -> None:
    harness.supplier.quote.return_value = quote("supplier_quote_price_changed")

    with pytest.raises(APIError) as excinfo:
        harness.service.create(AGENT, flight_request(), KEY, NOW)

    assert error_code(excinfo) == "FARE_CHANGED"
    assert excinfo.value.details["current_unit_price"] == 14784.0
    harness.supplier.reserve.assert_not_called()
    harness.wallet.debit.assert_not_called()
    assert harness.repo.rows == {}


@allure.story("Fare change")
def test_stale_price_bug_switch_charges_old_price(harness: Harness, monkeypatch) -> None:
    """The seeded BUG-04 path, exercised deliberately: documents what the bug does."""
    monkeypatch.setenv("BUG_MODE", "true")
    monkeypatch.setenv("BUGS", "BUG-04")
    harness.supplier.quote.return_value = quote("supplier_quote_price_changed")
    booking, _ = harness.service.create(AGENT, flight_request(), KEY, NOW)
    assert float(booking.unit_price) == FARE  # stale price, not 14784


@allure.story("Availability")
def test_sold_out_quote_is_rejected_without_reserving(harness: Harness) -> None:
    harness.supplier.quote.return_value = quote("supplier_quote_sold_out")
    with pytest.raises(APIError) as excinfo:
        harness.service.create(AGENT, flight_request(), KEY, NOW)
    assert error_code(excinfo) == "SOLD_OUT"
    harness.supplier.reserve.assert_not_called()


@allure.story("Compensation")
def test_reserve_failure_discards_pending_booking(harness: Harness) -> None:
    harness.supplier.reserve.side_effect = APIError(409, "SOLD_OUT", "gone")
    with pytest.raises(APIError, match="gone"):
        harness.service.create(AGENT, flight_request(), KEY, NOW)
    harness.wallet.debit.assert_not_called()
    assert harness.repo.rows == {} and len(harness.repo.deleted) == 1


@allure.story("Compensation")
def test_payment_failure_releases_the_seat(harness: Harness) -> None:
    harness.wallet.debit.side_effect = APIError(402, "INSUFFICIENT_FUNDS", "low balance")
    with pytest.raises(APIError) as excinfo:
        harness.service.create(AGENT, flight_request(adults=2), KEY, NOW)
    assert error_code(excinfo) == "INSUFFICIENT_FUNDS"
    booking_id = harness.repo.deleted[0]
    harness.supplier.release.assert_called_once_with("FL-TF4F5066818", 2, booking_id)
    assert harness.repo.rows == {}


@allure.story("Compensation")
def test_release_failure_does_not_mask_payment_error(harness: Harness) -> None:
    harness.wallet.debit.side_effect = APIError(402, "INSUFFICIENT_FUNDS", "low balance")
    harness.supplier.release.side_effect = APIError(502, "SUPPLIER_ERROR", "down")
    with pytest.raises(APIError) as excinfo:
        harness.service.create(AGENT, flight_request(), KEY, NOW)
    assert error_code(excinfo) == "INSUFFICIENT_FUNDS"


@allure.story("Supplier failures")
@pytest.mark.parametrize("code", ["SUPPLIER_TIMEOUT", "SUPPLIER_ERROR", "SUPPLIER_BAD_RESPONSE"])
def test_supplier_errors_propagate_untouched(harness: Harness, code: str) -> None:
    harness.supplier.quote.side_effect = APIError(502, code, "supplier problem")
    with pytest.raises(APIError) as excinfo:
        harness.service.create(AGENT, flight_request(), KEY, NOW)
    assert error_code(excinfo) == code
    assert harness.repo.rows == {}
    harness.wallet.debit.assert_not_called()


@allure.story("Validation")
def test_validation_runs_before_calling_the_supplier(harness: Harness) -> None:
    with pytest.raises(APIError) as excinfo:
        harness.service.create(AGENT, flight_request(adults=1, infants=2), KEY, NOW)
    assert error_code(excinfo) == "VALIDATION_ERROR"
    harness.supplier.quote.assert_not_called()


@allure.story("Validation")
def test_departed_flight_is_rejected(harness: Harness) -> None:
    after_departure = NOW + timedelta(days=6)
    with pytest.raises(APIError, match="already started"):
        harness.service.create(AGENT, flight_request(), KEY, after_departure)


# ----------------------------------------------------------------------------- idempotency


@allure.story("Idempotency")
def test_identical_retry_is_a_replay(harness: Harness) -> None:
    request = flight_request()
    first, _ = harness.service.create(AGENT, request, KEY, NOW)
    again, replayed = harness.service.create(AGENT, request, KEY, NOW)
    assert replayed and again.id == first.id
    harness.supplier.quote.assert_called_once()
    harness.wallet.debit.assert_called_once()


@allure.story("Idempotency")
def test_same_key_different_body_is_rejected(harness: Harness) -> None:
    harness.service.create(AGENT, flight_request(), KEY, NOW)
    with pytest.raises(APIError) as excinfo:
        harness.service.create(AGENT, flight_request(adults=2), KEY, NOW)
    assert error_code(excinfo) == "IDEMPOTENCY_KEY_REUSED"


@allure.story("Idempotency")
def test_retry_while_original_is_pending(harness: Harness) -> None:
    request = flight_request()
    booking, _ = harness.service.create(AGENT, request, KEY, NOW)
    booking.status = BookingStatus.PENDING
    with pytest.raises(APIError) as excinfo:
        harness.service.create(AGENT, request, KEY, NOW)
    assert error_code(excinfo) == "IDEMPOTENCY_IN_PROGRESS"


@allure.story("Idempotency")
def test_lost_race_on_insert_returns_the_winner(harness: Harness, mocker) -> None:
    request = flight_request()
    winner, _ = harness.service.create(AGENT, request, KEY, NOW)
    harness.supplier.reset_mock()
    # Simulate: the lookup missed (race), then the unique constraint fired on insert.
    mocker.patch.object(harness.repo, "find_by_idempotency_key", side_effect=[None, winner])
    mocker.patch.object(harness.repo, "add_pending", side_effect=DuplicateIdempotencyKey(KEY))

    booking, replayed = harness.service.create(AGENT, request, KEY, NOW)

    assert replayed and booking.id == winner.id
    harness.supplier.reserve.assert_not_called()


# ----------------------------------------------------------------------------- cancel


@pytest.fixture
def confirmed(harness: Harness):
    booking, _ = harness.service.create(AGENT, flight_request(), KEY, NOW)
    return booking


@allure.story("Cancel")
@pytest.mark.parametrize(("hours_before", "refund"), [(100, FARE), (48, FARE / 2), (5, 0.0)])
def test_cancel_refund_amount_and_calls(
    harness: Harness, confirmed, hours_before: int, refund: float
) -> None:
    at = as_utc(confirmed.travel_start) - timedelta(hours=hours_before)
    cancelled = harness.service.cancel(AGENT, confirmed.id, at)

    assert cancelled.status == BookingStatus.CANCELLED
    assert float(cancelled.refund_amount) == refund
    if refund:
        harness.wallet.refund.assert_called_once_with(
            AGENT,
            refund,
            reference=f"{confirmed.id}:CANCEL",
            booking_ref=confirmed.id,
            description=f"Refund {int(refund / FARE * 100)}% for {confirmed.id}",
        )
    else:
        harness.wallet.refund.assert_not_called()
    harness.supplier.release.assert_called_once_with(confirmed.item_id, 1, confirmed.id)


@allure.story("Cancel")
def test_second_cancel_is_rejected_without_money_movement(harness: Harness, confirmed) -> None:
    harness.service.cancel(AGENT, confirmed.id, NOW)
    harness.wallet.refund.reset_mock()
    with pytest.raises(APIError) as excinfo:
        harness.service.cancel(AGENT, confirmed.id, NOW)
    assert error_code(excinfo) == "ALREADY_CANCELLED"
    harness.wallet.refund.assert_not_called()


@allure.story("Access control")
@pytest.mark.parametrize("operation", ["get", "cancel", "refund_preview"])
def test_other_agents_cannot_touch_the_booking(harness: Harness, confirmed, operation) -> None:
    method = getattr(harness.service, operation)
    args = ("AGOTHER", confirmed.id) + (() if operation == "get" else (NOW,))
    with pytest.raises(APIError) as excinfo:
        method(*args)
    assert error_code(excinfo) == "BOOKING_NOT_FOUND"


@allure.story("Cancel")
def test_wallet_failure_during_refund_keeps_booking_confirmed(harness: Harness, confirmed) -> None:
    harness.wallet.refund.side_effect = APIError(504, "WALLET_TIMEOUT", "slow")
    with pytest.raises(APIError):
        harness.service.cancel(AGENT, confirmed.id, NOW)
    assert harness.repo.rows[confirmed.id].status == BookingStatus.CONFIRMED
    assert call(confirmed.item_id, 1, confirmed.id) not in harness.supplier.release.mock_calls
