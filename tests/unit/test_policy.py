"""Pure business rules: no I/O, so boundaries can be checked exhaustively and fast."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import allure
import pytest

from booking_service import policy
from booking_service.schemas import PassengerType
from common.errors import APIError

pytestmark = [pytest.mark.unit, allure.feature("Business rules (unit)")]

DEPARTURE = datetime(2027, 3, 1, 12, 0, tzinfo=UTC)


@allure.story("Refund policy")
@pytest.mark.parametrize(
    ("before", "expected"),
    [
        (timedelta(days=30), 100),
        (timedelta(hours=72, microseconds=1), 100),
        (timedelta(hours=72), 50),
        (timedelta(hours=48), 50),
        (timedelta(hours=24), 50),
        (timedelta(hours=24) - timedelta(microseconds=1), 0),
        (timedelta(0), 0),
        (-timedelta(hours=1), 0),
    ],
)
def test_refund_percentage(before: timedelta, expected: int) -> None:
    assert policy.refund_percentage(DEPARTURE, DEPARTURE - before) == expected


@allure.story("Refund policy")
@pytest.mark.parametrize(
    ("total", "pct", "expected"),
    [
        ("1000.00", 50, "500.00"),
        ("1234.57", 50, "617.29"),
        ("0.01", 50, "0.01"),
        ("999.99", 0, "0.00"),
        ("999.99", 100, "999.99"),
    ],
)
def test_refund_amount_rounds_half_up(total: str, pct: int, expected: str) -> None:
    assert policy.refund_amount(Decimal(total), pct) == Decimal(expected)


@allure.story("Pricing")
@pytest.mark.parametrize(
    ("adults", "children", "infants", "expected"),
    [(1, 0, 0, "4999.99"), (2, 1, 0, "14999.97"), (1, 0, 1, "5499.99"), (2, 0, 2, "10999.98")],
)
def test_flight_total(adults: int, children: int, infants: int, expected: str) -> None:
    counts = policy.PassengerCounts(adults, children, infants)
    assert policy.flight_total(Decimal("4999.99"), counts) == Decimal(expected)


def test_hotel_total() -> None:
    assert policy.hotel_total(Decimal("3333.33"), nights=3, rooms=2) == Decimal("19999.98")


@allure.story("Passenger mix")
@pytest.mark.parametrize(
    ("adults", "children", "infants", "message"),
    [
        (0, 1, 0, "At least one adult"),
        (0, 0, 1, "At least one adult"),
        (9, 1, 0, "At most 9"),
        (1, 0, 2, "infant"),
    ],
)
def test_invalid_counts(adults: int, children: int, infants: int, message: str) -> None:
    with pytest.raises(APIError) as excinfo:
        policy.validate_counts(adults, children, infants)
    assert message in excinfo.value.message


@pytest.mark.parametrize(("adults", "children", "infants"), [(1, 0, 0), (9, 0, 9), (1, 8, 1)])
def test_valid_counts(adults: int, children: int, infants: int) -> None:
    policy.validate_counts(adults, children, infants)


@allure.story("Passenger age")
@pytest.mark.parametrize(
    ("dob", "on", "age"),
    [
        (date(2020, 3, 1), date(2027, 3, 1), 7),
        (date(2020, 3, 2), date(2027, 3, 1), 6),
        (date(2020, 2, 29), date(2027, 2, 28), 6),  # leap-day birthday not reached yet
        (date(2020, 2, 29), date(2027, 3, 1), 7),
    ],
)
def test_age_on(dob: date, on: date, age: int) -> None:
    assert policy.age_on(dob, on) == age


@pytest.mark.parametrize(
    ("age", "expected"),
    [
        (0, PassengerType.INFANT),
        (1, PassengerType.INFANT),
        (2, PassengerType.CHILD),
        (11, PassengerType.CHILD),
        (12, PassengerType.ADULT),
        (90, PassengerType.ADULT),
    ],
)
def test_type_for_age(age: int, expected: PassengerType) -> None:
    assert policy.type_for_age(age) is expected


@allure.story("Dates")
def test_return_date_rules() -> None:
    day = date(2027, 3, 1)
    policy.validate_return_date(day, None)
    policy.validate_return_date(day, day)
    with pytest.raises(APIError):
        policy.validate_return_date(day, day - timedelta(days=1))


@pytest.mark.parametrize(
    ("check_in_offset", "nights", "ok"),
    [(0, 1, True), (0, 30, True), (0, 31, False), (0, 0, False), (-1, 2, False)],
)
def test_validate_stay(check_in_offset: int, nights: int, ok: bool) -> None:
    today = date(2027, 3, 1)
    check_in = today + timedelta(days=check_in_offset)
    check_out = check_in + timedelta(days=nights)
    if ok:
        assert policy.validate_stay(check_in, check_out, today) == nights
    else:
        with pytest.raises(APIError):
            policy.validate_stay(check_in, check_out, today)


@allure.story("Pagination")
@pytest.mark.parametrize("total", range(0, 8))
@pytest.mark.parametrize("page_size", [1, 2, 3, 10])
def test_paginate_covers_every_item_once(total: int, page_size: int) -> None:
    items = list(range(total))
    first = policy.paginate(items, 1, page_size)
    pages = [policy.paginate(items, p, page_size).items for p in range(1, first.total_pages + 1)]
    assert [i for page in pages for i in page] == items
    assert first.total == total
    assert first.total_pages == -(-total // page_size)
