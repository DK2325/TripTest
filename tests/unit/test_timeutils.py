from datetime import UTC, date, datetime

import allure
import pytest

from booking_service.timeutils import agent_today, flight_local_times, hotel_stay_utc

pytestmark = [pytest.mark.unit, allure.feature("Time zones (unit)")]


@pytest.mark.parametrize(
    ("depart_utc", "arrive_utc", "origin", "destination", "dep_local", "arr_local", "offset"),
    [
        (
            "2027-01-15T17:00",
            "2027-01-15T20:45",
            "Asia/Kolkata",
            "Asia/Dubai",
            "2027-01-15T22:30:00+05:30",
            "2027-01-16T00:45:00+04:00",
            1,
        ),
        (
            "2027-01-15T22:00",
            "2027-01-16T02:30",
            "Asia/Singapore",
            "Asia/Kolkata",
            "2027-01-16T06:00:00+08:00",
            "2027-01-16T08:00:00+05:30",
            0,
        ),
        (
            "2027-01-15T05:00",
            "2027-01-15T07:00",
            "Asia/Kolkata",
            "Asia/Kolkata",
            "2027-01-15T10:30:00+05:30",
            "2027-01-15T12:30:00+05:30",
            0,
        ),
    ],
)
def test_flight_local_times(
    depart_utc, arrive_utc, origin, destination, dep_local, arr_local, offset
) -> None:
    times = flight_local_times(
        datetime.fromisoformat(depart_utc).replace(tzinfo=UTC),
        datetime.fromisoformat(arrive_utc).replace(tzinfo=UTC),
        origin,
        destination,
    )
    assert times.departure_local.isoformat() == dep_local
    assert times.arrival_local.isoformat() == arr_local
    assert times.arrival_day_offset == offset


def test_hotel_stay_window_in_hotel_zone() -> None:
    start, end = hotel_stay_utc(date(2027, 1, 10), date(2027, 1, 12), "Asia/Dubai")
    assert start == datetime(2027, 1, 10, 10, 0, tzinfo=UTC)
    assert end == datetime(2027, 1, 12, 7, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("instant", "expected"),
    [("2027-01-10T18:29:59", date(2027, 1, 10)), ("2027-01-10T18:30:00", date(2027, 1, 11))],
)
def test_agent_today_rolls_over_at_ist_midnight(instant: str, expected: date) -> None:
    assert agent_today(datetime.fromisoformat(instant).replace(tzinfo=UTC)) == expected
