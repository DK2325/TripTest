"""Boundary values: money, ages, seats, stay length, pagination edges and repeat cancels."""

from datetime import date, timedelta

import allure
import pytest

from tests.core.actors import Agent, BookedTrip
from tests.core.assertions import assert_error, assert_money, assert_status
from tests.core.timeutil import at_local, ist_today, utc
from tests.data.factories import flight_booking, hotel_booking, passenger, unique_route

pytestmark = [
    pytest.mark.edge,
    pytest.mark.api,
    pytest.mark.regression,
    allure.feature("Boundary values"),
]


def years_before(day: date, years: int) -> date:
    return day.replace(year=day.year - years)


@allure.story("Wallet balance")
def test_balance_exactly_equal_to_fare_is_enough(agent_factory, flight_factory) -> None:
    agent = agent_factory(balance=5000)
    flight = flight_factory(price=5000)
    assert_status(agent.client.create_booking(flight_booking(flight)), 201)
    assert assert_status(agent.client.wallet(), 200)["balance"] == 0


@allure.story("Wallet balance")
@pytest.mark.negative
def test_one_paisa_short_is_rejected(agent_factory, flight_factory) -> None:
    agent = agent_factory(balance=4999.99)
    flight = flight_factory(price=5000)
    assert_error(agent.client.create_booking(flight_booking(flight)), 402, "INSUFFICIENT_FUNDS")


@allure.story("Passenger age")
@pytest.mark.parametrize(
    ("years", "days_extra", "valid_type"),
    [
        pytest.param(2, 0, "child", id="2nd-birthday-on-travel-day-is-child"),
        pytest.param(2, -1, "infant", id="day-before-2nd-birthday-is-infant"),
        pytest.param(12, 0, "adult", id="12th-birthday-on-travel-day-is-adult"),
        pytest.param(12, -1, "child", id="day-before-12th-birthday-is-child"),
    ],
)
def test_age_boundaries_on_travel_date(
    agent: Agent, flight_factory, years: int, days_extra: int, valid_type: str
) -> None:
    flight = flight_factory()
    travel = date.fromisoformat(flight["depart_at"][:10])
    dob = years_before(travel, years) - timedelta(days=days_extra)
    pax = [passenger("adult", travel), passenger(valid_type, travel, date_of_birth=dob.isoformat())]
    assert_status(agent.client.create_booking(flight_booking(flight, passengers=pax)), 201)


@allure.story("Seats")
@pytest.mark.parametrize(("seats", "adults", "status"), [(2, 2, 201), (2, 3, 409), (1, 1, 201)])
def test_seat_capacity_edge(
    agent: Agent, flight_factory, seats: int, adults: int, status: int
) -> None:
    flight = flight_factory(seats=seats, price=1000)
    response = agent.client.create_booking(flight_booking(flight, adults=adults))
    assert response.status_code == status, response.text


@allure.story("Stay length")
@pytest.mark.parametrize(("nights", "status"), [(1, 201), (30, 201), (31, 422)])
def test_stay_length_edges(agent: Agent, hotel_factory, nights: int, status: int) -> None:
    hotel = hotel_factory(price_per_night=500)
    body = hotel_booking(hotel, ist_today() + timedelta(days=5), nights=nights)
    assert agent.client.create_booking(body).status_code == status


@allure.story("Last-minute")
def test_flight_one_hour_out_is_bookable_with_no_refund(agent: Agent, flight_factory) -> None:
    flight = flight_factory(hours_ahead=1)
    booking = assert_status(agent.client.create_booking(flight_booking(flight)), 201)
    preview = assert_status(agent.client.refund_preview(booking["id"]), 200)
    assert preview["refund_percentage"] == 0


@allure.story("Pagination")
@pytest.mark.catches("BUG-09")
@pytest.mark.parametrize("page_size", [1, 2, 3, 4, 5])
def test_paging_through_four_results_sees_all_four(
    agent: Agent, flight_factory, page_size: int
) -> None:
    origin, destination = unique_route()
    day = ist_today() + timedelta(days=8)
    created = {
        flight_factory(route=(origin, destination), depart_at=at_local(day, f"0{h}:00"))["id"]
        for h in range(4)
    }
    seen, page = [], 1
    while True:
        body = assert_status(
            agent.client.search_flights(
                origin=origin,
                destination=destination,
                departure_date=day.isoformat(),
                page=page,
                page_size=page_size,
            ),
            200,
        )
        seen += [f["id"] for f in body["items"]]
        if page >= body["total_pages"]:
            break
        page += 1
    assert sorted(seen) == sorted(created)


@allure.story("Repeat cancellation")
@allure.severity(allure.severity_level.CRITICAL)
@pytest.mark.negative
@pytest.mark.catches("BUG-10")
def test_second_cancel_is_rejected_and_refunds_once(booked_flight: BookedTrip) -> None:
    agent, booking = booked_flight.agent, booked_flight.booking
    at = utc(booking["travel_start"]) - timedelta(hours=48)  # 50% band
    assert_status(agent.client.cancel(booking["id"], at=at), 200)

    assert_error(agent.client.cancel(booking["id"], at=at), 409, "ALREADY_CANCELLED")

    refunds = [
        t for t in assert_status(agent.client.transactions(), 200)["items"] if t["type"] == "REFUND"
    ]
    assert len(refunds) == 1
    assert_money(
        assert_status(agent.client.wallet(), 200)["balance"],
        agent.initial_balance - booking["total_amount"] / 2,
    )
