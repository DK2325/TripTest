"""Time zones and midnight. Storage is UTC; agents read local airport times."""

from datetime import date, timedelta

import allure
import pytest

from tests.core.actors import Agent
from tests.core.assertions import assert_status, first
from tests.core.timeutil import at_local, ist_today
from tests.data.factories import flight_booking, hotel_booking, unique_route

pytestmark = [
    pytest.mark.edge,
    pytest.mark.api,
    pytest.mark.regression,
    allure.feature("Time zones"),
]

DAY = ist_today() + timedelta(days=12)

CROSSES_MIDNIGHT = pytest.mark.catches("BUG-06")

RED_EYES = [
    # departs (local), origin tz, destination tz, minutes, expected local arrival
    pytest.param(
        "22:30",
        "Asia/Kolkata",
        "Asia/Dubai",
        225,
        "00:45",
        1,
        id="DEL-DXB-red-eye",
        marks=CROSSES_MIDNIGHT,
    ),
    pytest.param(
        "23:10",
        "Asia/Kolkata",
        "Asia/Kolkata",
        135,
        "01:25",
        1,
        id="domestic-past-midnight",
        marks=CROSSES_MIDNIGHT,
    ),
    pytest.param(
        "23:35",
        "Asia/Kolkata",
        "Asia/Singapore",
        260,
        "06:25",
        1,
        id="BLR-SIN-overnight",
        marks=CROSSES_MIDNIGHT,
    ),
    pytest.param("21:00", "Asia/Kolkata", "Asia/Dubai", 120, "21:30", 0, id="same-day-westbound"),
]


def search_one(agent: Agent, flight: dict, day: date) -> dict:
    body = assert_status(
        agent.client.search_flights(
            origin=flight["origin"],
            destination=flight["destination"],
            departure_date=day.isoformat(),
        ),
        200,
    )
    route = f"{flight['origin']}-{flight['destination']}"
    assert body["total"] == 1, f"expected total 1 for {route} on {day}: {body}"
    return first(body["items"], f"flight for {route} on {day} (total says {body['total']})")


@pytest.mark.parametrize(
    ("depart", "origin_tz", "dest_tz", "minutes", "arrive", "offset"), RED_EYES
)
def test_arrival_local_date_and_day_offset(
    agent: Agent, flight_factory, depart, origin_tz, dest_tz, minutes, arrive, offset
) -> None:
    flight = flight_factory(
        depart_at=at_local(DAY, depart, origin_tz),
        origin_tz=origin_tz,
        destination_tz=dest_tz,
        duration_minutes=minutes,
        international=origin_tz != dest_tz,
    )
    result = search_one(agent, flight, DAY)
    expected_arrival_day = DAY + timedelta(days=offset)
    assert result["departure_local"].startswith(f"{DAY.isoformat()}T{depart}")
    assert result["arrival_local"].startswith(f"{expected_arrival_day.isoformat()}T{arrive}")
    assert result["arrival_day_offset"] == offset


@pytest.mark.catches("BUG-06")
def test_booking_details_carry_the_correct_arrival(agent: Agent, flight_factory) -> None:
    flight = flight_factory(
        depart_at=at_local(DAY, "22:30"),
        destination_tz="Asia/Dubai",
        duration_minutes=225,
        international=True,
    )
    booking = assert_status(agent.client.create_booking(flight_booking(flight)), 201)
    next_day = (DAY + timedelta(days=1)).isoformat()
    assert booking["details"]["arrival_local"].startswith(f"{next_day}T00:45")
    assert booking["details"]["arrival_day_offset"] == 1


def test_search_uses_local_departure_date_not_utc(agent: Agent, flight_factory) -> None:
    """00:20 IST on DAY is still the previous day in UTC; it must be found under DAY."""
    origin, destination = unique_route()
    flight = flight_factory(route=(origin, destination), depart_at=at_local(DAY, "00:20"))
    assert flight["depart_at"].startswith((DAY - timedelta(days=1)).isoformat())
    assert search_one(agent, flight, DAY)["id"] == flight["id"]
    previous = agent.client.search_flights(
        origin=origin, destination=destination, departure_date=(DAY - timedelta(days=1)).isoformat()
    )
    assert assert_status(previous, 200)["total"] == 0


def test_eastbound_departure_from_utc_plus_8(agent: Agent, flight_factory) -> None:
    """Singapore 06:00 is 22:00 UTC the day before; the local date is what agents search."""
    flight = flight_factory(
        depart_at=at_local(DAY, "06:00", "Asia/Singapore"),
        origin_tz="Asia/Singapore",
        destination_tz="Asia/Kolkata",
        duration_minutes=270,
        international=True,
    )
    result = search_one(agent, flight, DAY)
    assert result["departure_local"] == f"{DAY.isoformat()}T06:00:00+08:00"
    assert result["arrival_local"] == f"{DAY.isoformat()}T08:00:00+05:30"


def test_hotel_stay_window_uses_hotel_local_time(agent: Agent, hotel_factory) -> None:
    hotel = hotel_factory(country="AE", timezone="Asia/Dubai")
    booking = assert_status(agent.client.create_booking(hotel_booking(hotel, DAY, nights=1)), 201)
    assert booking["travel_start"].startswith(f"{DAY.isoformat()}T10:00:00")  # 14:00 GST
    assert booking["travel_end"].startswith(f"{(DAY + timedelta(days=1)).isoformat()}T07:00:00")
