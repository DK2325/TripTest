"""DRAFT pytest skeletons for: Change Travel Date of Flight Booking.

Generated from docs/acceptance/booking_modification.md by tools/ai_testgen.
Not collected by the suite (drafts/ is outside testpaths). To adopt a case: move it to
tests/api/, replace the skip with real steps using the fixtures in tests/conftest.py,
and delete this header.
"""

import pytest


@pytest.mark.api
def test_tc_01_higher_fare_is_charged(agent, flight_factory) -> None:
    """TC-01 [P1] Higher fare is charged

    Covers: AC-01, R1, R2, R3, R4, R5, R6, R7, R9
    Preconditions: Confirmed booking BKG123 with 1 adult, total 5000.00 INR, departure 2027-01-15T17:00:00Z, wallet balance 2000.00 INR. New flight FL-3F2A9C10 on same route departs 2027-01-18T17:00:00Z, unit price 6200.00 INR, seats available.
    Steps:
      1. PATCH /bookings/BKG123/travel-date with body {"new_item_id":"FL-3F2A9C10","expected_unit_price":6200.00} and bearer token
    Expected: 200 OK, response body matches ModificationOut with previous_total 5000.00, new_total 6200.00, fare_difference 1200.00, wallet_action "CHARGED", modification_count incremented to 1. Booking item_id updated to FL-3F2A9C10, departure updated. Wallet balance now 800.00 INR with debit reference "BKG123:MOD1". One seat held on FL-3F2A9C10 and released on previous flight.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
def test_tc_02_lower_fare_is_refunded(agent, flight_factory) -> None:
    """TC-02 [P1] Lower fare is refunded

    Covers: AC-02, R1, R2, R4, R5, R6, R7, R9
    Preconditions: Confirmed booking BKG124 with 1 adult, total 5000.00 INR, departure 2027-02-01T10:00:00Z, wallet balance 500.00 INR. New flight FL-4B5C6D7E same route departs 2027-02-04T10:00:00Z, unit price 4100.00 INR, seats available.
    Steps:
      1. PATCH /bookings/BKG124/travel-date with body {"new_item_id":"FL-4B5C6D7E","expected_unit_price":4100.00}
    Expected: 200 OK, fare_difference -900.00, wallet_action "REFUNDED", modification_count 1, booking total 4100.00 INR, wallet balance 1400.00 INR with credit reference "BKG124:MOD1". Seat held on new flight, old seat released.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
def test_tc_03_same_fare_no_money_movement(agent, flight_factory) -> None:
    """TC-03 [P2] Same fare no money movement

    Covers: AC-03, R1, R2, R4, R5, R6, R7, R9
    Preconditions: Confirmed booking BKG125 with 1 adult, total 5000.00 INR, departure 2027-03-10T08:00:00Z, wallet balance 3000.00 INR. New flight FL-5D6E7F8G same route departs 2027-03-13T08:00:00Z, unit price 5000.00 INR, seats available.
    Steps:
      1. PATCH /bookings/BKG125/travel-date with body {"new_item_id":"FL-5D6E7F8G","expected_unit_price":5000.00}
    Expected: 200 OK, fare_difference 0.00, wallet_action "NONE", modification_count 1, booking total unchanged, wallet balance unchanged, seat held on new flight, old seat released.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.negative
def test_tc_04_fare_changed_since_search(agent, flight_factory) -> None:
    """TC-04 [P1] Fare changed since search

    Covers: AC-04, R5
    Preconditions: Confirmed booking BKG126 total 5000.00 INR, departure 2027-04-20T12:00:00Z. New flight FL-6G7H8I9J same route unit price now 5600.00 INR (12% higher), seats available. Agent sends expected_unit_price 5000.00 INR.
    Steps:
      1. PATCH /bookings/BKG126/travel-date with body {"new_item_id":"FL-6G7H8I9J","expected_unit_price":5000.00}
    Expected: 409 FARE_CHANGED, response includes current_unit_price 5600.00, new_total 5600.00, fare_difference 600.00, no changes to booking, wallet or seat allocations.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.negative
def test_tc_05_insufficient_funds_for_higher_fare(agent, flight_factory) -> None:
    """TC-05 [P1] Insufficient funds for higher fare

    Covers: AC-05, R8
    Preconditions: Confirmed booking BKG127 total 5000.00 INR, departure 2027-05-05T09:00:00Z, wallet balance 100.00 INR. New flight FL-7H8I9J0K same route unit price 6200.00 INR, seats available.
    Steps:
      1. PATCH /bookings/BKG127/travel-date with body {"new_item_id":"FL-7H8I9J0K","expected_unit_price":6200.00}
    Expected: 402 INSUFFICIENT_FUNDS, booking unchanged, no seat held on new flight, old seat remains held.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.negative
def test_tc_06_new_flight_sold_out(agent, flight_factory) -> None:
    """TC-06 [P1] New flight sold out

    Covers: AC-06
    Preconditions: Confirmed booking BKG128 total 5000.00 INR, departure 2027-06-15T14:00:00Z. New flight FL-8I9J0K1L same route has zero seats available.
    Steps:
      1. PATCH /bookings/BKG128/travel-date with body {"new_item_id":"FL-8I9J0K1L","expected_unit_price":5000.00}
    Expected: 409 SOLD_OUT, booking unchanged, no seat changes.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.edge
def test_tc_07_change_at_exact_24_hour_window_succeeds(agent, flight_factory) -> None:
    """TC-07 [P2] Change at exact 24‑hour window succeeds

    Covers: AC-07, R3
    Preconditions: Confirmed booking BKG129 departure 2027-07-20T10:00:00Z, request made at 2027-07-19T10:00:00Z (exactly 24h before). New flight FL-9J0K1L2M same route unit price 5000.00 INR, seats available.
    Steps:
      1. PATCH /bookings/BKG129/travel-date with body {"new_item_id":"FL-9J0K1L2M","expected_unit_price":5000.00}
    Expected: 200 OK, modification succeeds as per AC-03 scenario (same fare).
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.edge
def test_tc_08_change_1_second_before_24_hour_window_fails(agent, flight_factory) -> None:
    """TC-08 [P2] Change 1 second before 24‑hour window fails

    Covers: AC-07, R3
    Preconditions: Confirmed booking BKG130 departure 2027-08-10T15:00:00Z, request made at 2027-08-09T15:00:01Z (23h59m59s before). New flight FL-0K1L2M3N same route unit price 5000.00 INR, seats available.
    Steps:
      1. PATCH /bookings/BKG130/travel-date with body {"new_item_id":"FL-0K1L2M3N","expected_unit_price":5000.00}
    Expected: 422 MODIFICATION_WINDOW_CLOSED, booking unchanged.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.negative
def test_tc_09_different_route_rejected(agent, flight_factory) -> None:
    """TC-09 [P2] Different route rejected

    Covers: AC-08, R4
    Preconditions: Confirmed booking BKG131 total 5000.00 INR, route A→B. New flight FL-1L2M3N4O route A→C, unit price 5000.00 INR, seats available.
    Steps:
      1. PATCH /bookings/BKG131/travel-date with body {"new_item_id":"FL-1L2M3N4O","expected_unit_price":5000.00}
    Expected: 422 VALIDATION_ERROR on field new_item_id, booking unchanged.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.negative
def test_tc_10_infant_ages_out_on_new_date(agent, flight_factory) -> None:
    """TC-10 [P2] Infant ages out on new date

    Covers: AC-09, R10
    Preconditions: Confirmed booking BKG132 with 1 infant (DOB 2025-08-01), original departure 2027-09-01T10:00:00Z. New flight departs 2027-10-02T10:00:00Z (infant turns 2 on 2027-08-01, thus >2 on new date).
    Steps:
      1. PATCH /bookings/BKG132/travel-date with body {"new_item_id":"FL-2M3N4O5P","expected_unit_price":5000.00}
    Expected: 422 VALIDATION_ERROR on passenger type, booking unchanged.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.negative
def test_tc_11_another_agent_s_booking_not_found(agent, flight_factory) -> None:
    """TC-11 [P2] Another agent's booking not found

    Covers: AC-10, R12
    Preconditions: Agent token does not have access to booking BKG999 (belongs to another agency).
    Steps:
      1. PATCH /bookings/BKG999/travel-date with body {"new_item_id":"FL-3N4O5P6Q","expected_unit_price":5000.00}
    Expected: 404 BOOKING_NOT_FOUND, no changes to any booking.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.negative
def test_tc_12_cancelled_booking_cannot_be_changed(agent, flight_factory) -> None:
    """TC-12 [P2] Cancelled booking cannot be changed

    Covers: AC-11, R2
    Preconditions: Booking BKG133 status CANCELLED, total 5000.00 INR.
    Steps:
      1. PATCH /bookings/BKG133/travel-date with body {"new_item_id":"FL-4O5P6Q7R","expected_unit_price":5000.00}
    Expected: 409 ALREADY_CANCELLED, booking unchanged.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.negative
def test_tc_13_hotel_booking_modification_not_supported(agent, flight_factory) -> None:
    """TC-13 [P2] Hotel booking modification not supported

    Covers: AC-11, R1
    Preconditions: Booking BKG134 type HOTEL, status CONFIRMED.
    Steps:
      1. PATCH /bookings/BKG134/travel-date with body {"new_item_id":"HT-5P6Q7R8S","expected_unit_price":8000.00}
    Expected: 422 MODIFICATION_NOT_SUPPORTED, booking unchanged.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
@pytest.mark.edge
def test_tc_14_idempotent_retry_safe_for_successful_change(agent, flight_factory) -> None:
    """TC-14 [P1] Idempotent retry safe for successful change

    Covers: AC-12, R7
    Preconditions: Confirmed booking BKG135 total 5000.00 INR, wallet balance 2000.00 INR. New flight FL-6P7Q8R9S same route unit price 6200.00 INR, seats available. First PATCH succeeds as in AC-01.
    Steps:
      1. PATCH /bookings/BKG135/travel-date with body {"new_item_id":"FL-6P7Q8R9S","expected_unit_price":6200.00}
      2. PATCH /bookings/BKG135/travel-date with same body and Idempotency-Key "key-123"
    Expected: Both responses 200 OK, fare_difference 1200.00, wallet_action CHARGED only on first, modification_count remains 1, wallet balance debited once.
    """
    pytest.skip("draft: not implemented")


@pytest.mark.api
def test_tc_15_no_op_when_changing_to_same_flight(agent, flight_factory) -> None:
    """TC-15 [P2] No‑op when changing to same flight

    Covers: AC-11, R11
    Preconditions: Confirmed booking BKG136 on flight FL-7Q8R9S0T, total 5000.00 INR, wallet balance 1500.00 INR.
    Steps:
      1. PATCH /bookings/BKG136/travel-date with body {"new_item_id":"FL-7Q8R9S0T","expected_unit_price":5000.00}
    Expected: 200 OK, wallet_action NONE, fare_difference 0, modification_count unchanged (still 0), wallet balance unchanged, no seat changes.
    """
    pytest.skip("draft: not implemented")
