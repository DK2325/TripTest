from datetime import date, timedelta

import allure
import pytest

from tests.core.actors import Agent, BookedTrip
from tests.core.assertions import assert_error, assert_money, assert_status
from tests.core.timeutil import ist_today
from tests.data.factories import flight_booking, hotel_booking, idempotency_key, passenger

pytestmark = [pytest.mark.api, pytest.mark.regression, allure.feature("Bookings")]


def travel_date(flight: dict) -> date:
    return date.fromisoformat(flight["depart_at"][:10])


# ----------------------------------------------------------------------------- create


@allure.story("Create flight booking")
@allure.severity(allure.severity_level.CRITICAL)
def test_flight_booking_is_confirmed_and_charged(agent: Agent, flight: dict) -> None:
    body = flight_booking(flight, adults=2)
    booking = assert_status(agent.client.create_booking(body), 201)

    assert booking["status"] == "CONFIRMED"
    assert booking["id"].startswith("TC")
    assert booking["agent_id"] == agent.id
    assert booking["quantity"] == 2
    assert_money(booking["unit_price"], flight["price"])
    assert_money(booking["total_amount"], flight["price"] * 2)
    assert booking["details"]["flight_no"] == flight["flight_no"]
    assert [p["first_name"] for p in booking["passengers"]] == [
        p["first_name"] for p in body["passengers"]
    ]
    wallet = assert_status(agent.client.wallet(), 200)
    assert_money(wallet["balance"], agent.initial_balance - flight["price"] * 2)


@allure.story("Create flight booking")
def test_child_pays_full_fare_and_infant_pays_ten_percent(agent: Agent, flight_factory) -> None:
    flight = flight_factory(price=8000)
    body = flight_booking(flight, adults=1, children=1, infants=1)
    booking = assert_status(agent.client.create_booking(body), 201)
    assert booking["quantity"] == 2, "infants sit on a lap: no seat"
    assert_money(booking["total_amount"], 8000 * 2 + 800)


@allure.story("Create hotel booking")
def test_hotel_booking_charges_nights_times_rooms(agent: Agent, hotel_factory) -> None:
    hotel = hotel_factory(price_per_night=3500)
    check_in = ist_today() + timedelta(days=20)
    body = hotel_booking(hotel, check_in, nights=3, rooms=2, guests=3)
    booking = assert_status(agent.client.create_booking(body), 201)
    assert_money(booking["total_amount"], 3500 * 3 * 2)
    assert booking["details"]["nights"] == 3
    assert booking["details"]["check_in"] == check_in.isoformat()
    assert booking["passenger_count"] == 3


@allure.story("Create hotel booking")
def test_international_hotel_booking_with_passports(agent: Agent, hotel_factory) -> None:
    hotel = hotel_factory(country="AE", timezone="Asia/Dubai")
    body = hotel_booking(hotel, ist_today() + timedelta(days=15), guests=2)
    assert all(p["passport_number"] for p in body["passengers"])
    assert_status(agent.client.create_booking(body), 201)


@allure.story("Idempotency")
@pytest.mark.negative
@pytest.mark.parametrize(
    "key",
    [pytest.param(None, id="missing-header"), pytest.param("short", id="too-short")],
)
def test_booking_requires_idempotency_key(agent: Agent, flight: dict, key: str | None) -> None:
    response = agent.client.create_booking(flight_booking(flight), key=key)
    assert_error(response, 400, "IDEMPOTENCY_KEY_REQUIRED")
    assert assert_status(agent.client.list_bookings(), 200)["total"] == 0


# ----------------------------------------------------------------------------- validation

INVALID_PASSENGER_MIXES = [
    pytest.param(dict(adults=0, children=1), "At least one adult", id="child-only"),
    pytest.param(dict(adults=5, children=5), "At most 9", id="ten-seated"),
    pytest.param(
        dict(adults=1, infants=2),
        "infant",
        id="two-infants-one-adult",
        marks=pytest.mark.catches("BUG-08"),
    ),
    pytest.param(
        dict(adults=2, infants=3),
        "infant",
        id="three-infants-two-adults",
        marks=pytest.mark.catches("BUG-08"),
    ),
]


@allure.story("Validation")
@pytest.mark.negative
@pytest.mark.parametrize(("mix", "message"), INVALID_PASSENGER_MIXES)
def test_invalid_passenger_mix_is_rejected(
    agent: Agent, flight_factory, mix: dict, message: str
) -> None:
    flight = flight_factory(seats=20)
    response = agent.client.create_booking(flight_booking(flight, **mix))
    error = assert_error(response, 422, "VALIDATION_ERROR")
    assert message in error["message"]


@allure.story("Validation")
@pytest.mark.parametrize(
    "mix", [dict(adults=9), dict(adults=2, infants=2), dict(adults=4, children=5)]
)
def test_valid_passenger_mix_boundaries_are_accepted(
    agent: Agent, flight_factory, mix: dict
) -> None:
    flight = flight_factory(seats=9, price=1000)
    assert_status(agent.client.create_booking(flight_booking(flight, **mix)), 201)


def _with_passenger(flight: dict, **fields) -> dict:
    return flight_booking(flight, passengers=[passenger("adult", travel_date(flight), **fields)])


@allure.story("Validation")
@pytest.mark.negative
@pytest.mark.parametrize(
    ("fields", "field_suffix"),
    [
        pytest.param({"first_name": ""}, "first_name", id="empty-first-name"),
        pytest.param({"first_name": "R2-D2"}, "first_name", id="digits-in-name"),
        pytest.param({"last_name": "x" * 51}, "last_name", id="last-name-too-long"),
        pytest.param({"type": "senior"}, "type", id="unknown-type"),
        pytest.param({"date_of_birth": "1990-13-01"}, "date_of_birth", id="invalid-date"),
        pytest.param({"passport_number": "ab12"}, "passport_number", id="passport-format"),
        pytest.param({"nationality": "IND"}, "nationality", id="three-letter-nationality"),
    ],
)
def test_passenger_field_validation(
    agent: Agent, flight: dict, fields: dict, field_suffix: str
) -> None:
    error = assert_error(
        agent.client.create_booking(_with_passenger(flight, **fields)), 422, "VALIDATION_ERROR"
    )
    assert error["details"][0]["field"].endswith(field_suffix)


@allure.story("Validation")
@pytest.mark.negative
@pytest.mark.parametrize(
    ("pax_type", "age_days", "expected"),
    [
        pytest.param("adult", 11 * 365, "child", id="eleven-year-old-as-adult"),
        pytest.param("child", 400, "infant", id="one-year-old-as-child"),
        pytest.param("infant", 3 * 365, "child", id="three-year-old-as-infant"),
        pytest.param("child", 13 * 366, "adult", id="thirteen-year-old-as-child"),
    ],
)
def test_passenger_type_must_match_age_on_travel_date(
    agent: Agent, flight: dict, pax_type: str, age_days: int, expected: str
) -> None:
    dob = travel_date(flight) - timedelta(days=age_days)
    adult = passenger("adult", travel_date(flight))
    other = passenger(pax_type, travel_date(flight), date_of_birth=dob.isoformat())
    body = flight_booking(flight, passengers=[adult, other])
    error = assert_error(agent.client.create_booking(body), 422, "VALIDATION_ERROR")
    assert expected in error["message"]


@allure.story("Validation")
@pytest.mark.negative
def test_birth_date_after_travel_is_rejected(agent: Agent, flight: dict) -> None:
    dob = (travel_date(flight) + timedelta(days=1)).isoformat()
    body = _with_passenger(flight, date_of_birth=dob)
    assert_error(agent.client.create_booking(body), 422, "VALIDATION_ERROR")


@allure.story("Validation")
@pytest.mark.negative
def test_international_flight_requires_passport(agent: Agent, flight_factory) -> None:
    flight = flight_factory(international=True, destination_tz="Asia/Dubai")
    body = flight_booking(flight, adults=2)
    body["passengers"][1]["passport_number"] = None
    error = assert_error(agent.client.create_booking(body), 422, "VALIDATION_ERROR")
    assert error["details"][0]["field"] == "passengers.1.passport_number"


@allure.story("Validation")
def test_domestic_flight_does_not_need_passport(agent: Agent, flight: dict) -> None:
    body = flight_booking(flight)
    assert body["passengers"][0]["passport_number"] is None
    assert_status(agent.client.create_booking(body), 201)


@allure.story("Validation")
@pytest.mark.negative
@pytest.mark.parametrize(
    ("override", "status", "code"),
    [
        pytest.param({"expected_unit_price": 0}, 422, "VALIDATION_ERROR", id="zero-price"),
        pytest.param({"type": "train"}, 422, "VALIDATION_ERROR", id="unknown-type"),
        pytest.param({"passengers": []}, 422, "VALIDATION_ERROR", id="no-passengers"),
        pytest.param({"item_id": "FL-DOESNOTEXIST"}, 404, "ITEM_NOT_FOUND", id="unknown-item"),
        pytest.param({"type": "hotel"}, 422, "VALIDATION_ERROR", id="flight-id-as-hotel"),
    ],
)
def test_booking_request_validation(
    agent: Agent, flight: dict, override: dict, status: int, code: str
) -> None:
    body = flight_booking(flight, **override)
    assert_error(agent.client.create_booking(body), status, code)


@allure.story("Validation")
@pytest.mark.negative
@pytest.mark.parametrize(
    ("nights", "check_in_offset"),
    [
        pytest.param(0, 10, id="zero-nights"),
        pytest.param(2, -1, id="past-check-in"),
        pytest.param(31, 10, id="too-long"),
    ],
)
def test_hotel_stay_validation(
    agent: Agent, hotel_factory, nights: int, check_in_offset: int
) -> None:
    hotel = hotel_factory()
    body = hotel_booking(hotel, ist_today() + timedelta(days=check_in_offset), nights=nights)
    assert_error(agent.client.create_booking(body), 422, "VALIDATION_ERROR")


@allure.story("Validation")
@pytest.mark.negative
def test_departed_flight_cannot_be_booked(agent: Agent, flight_factory) -> None:
    flight = flight_factory(hours_ahead=-1)
    error = assert_error(
        agent.client.create_booking(flight_booking(flight)), 422, "VALIDATION_ERROR"
    )
    assert "already started" in error["message"]


@allure.story("Wallet")
@pytest.mark.negative
def test_insufficient_balance_is_rejected_and_nothing_is_kept(
    agent_factory, flight_factory, supplier_api
) -> None:
    poor = agent_factory(balance=1000)
    flight = flight_factory(price=5000, seats=5)
    error = assert_error(
        poor.client.create_booking(flight_booking(flight)), 402, "INSUFFICIENT_FUNDS"
    )
    assert error["details"] == {"balance": 1000.0, "required": 5000.0}
    assert assert_status(poor.client.list_bookings(), 200)["total"] == 0
    seats = assert_status(supplier_api.get_item(flight["id"]), 200)["seats_available"]
    assert seats == 5, "the reserved seat must be released when payment fails"


@pytest.mark.negative
def test_booking_requires_login(booking_api, flight: dict) -> None:
    assert_error(booking_api.create_booking(flight_booking(flight)), 401, "UNAUTHORIZED")


# ----------------------------------------------------------------------------- read


@allure.story("Booking details")
def test_get_own_booking(booked_flight: BookedTrip) -> None:
    client = booked_flight.agent.client
    fetched = assert_status(client.get_booking(booked_flight.booking["id"]), 200)
    assert fetched == booked_flight.booking


@allure.story("Booking details")
@pytest.mark.negative
def test_unknown_booking_is_404(agent: Agent) -> None:
    assert_error(agent.client.get_booking("TC00000000"), 404, "BOOKING_NOT_FOUND")


@allure.story("Booking history")
def test_history_is_newest_first_and_filterable(agent: Agent, flight_factory) -> None:
    ids = []
    for _ in range(3):
        ids.append(
            assert_status(agent.client.create_booking(flight_booking(flight_factory())), 201)["id"]
        )
    assert_status(agent.client.cancel(ids[0]), 200)

    history = assert_status(agent.client.list_bookings(), 200)
    assert [b["id"] for b in history["items"]] == list(reversed(ids))
    confirmed = assert_status(agent.client.list_bookings(status="CONFIRMED"), 200)
    assert {b["id"] for b in confirmed["items"]} == set(ids[1:])
    cancelled = assert_status(agent.client.list_bookings(status="CANCELLED"), 200)
    assert [b["id"] for b in cancelled["items"]] == [ids[0]]


@allure.story("Booking history")
def test_history_pagination(agent: Agent, flight_factory) -> None:
    for _ in range(3):
        assert_status(agent.client.create_booking(flight_booking(flight_factory())), 201)
    first = assert_status(agent.client.list_bookings(page_size=2), 200)
    second = assert_status(agent.client.list_bookings(page_size=2, page=2), 200)
    assert (first["total"], first["total_pages"]) == (3, 2)
    assert len(first["items"]) + len(second["items"]) == 3


@allure.story("Booking history")
def test_history_shows_only_my_bookings(booked_flight: BookedTrip, agent_factory) -> None:
    other = agent_factory()
    assert assert_status(other.client.list_bookings(), 200)["total"] == 0


@allure.story("Booking history")
@pytest.mark.negative
@pytest.mark.parametrize("params", [{"status": "PENDING"}, {"page": 0}, {"page_size": 100}])
def test_history_query_validation(agent: Agent, params: dict) -> None:
    assert_error(agent.client.list_bookings(**params), 422, "VALIDATION_ERROR")


def test_unique_idempotency_keys_create_separate_bookings(agent: Agent, flight: dict) -> None:
    body = flight_booking(flight)
    first = assert_status(agent.client.create_booking(body, key=idempotency_key()), 201)
    second = assert_status(agent.client.create_booking(body, key=idempotency_key()), 201)
    assert first["id"] != second["id"]
