from datetime import timedelta

import allure
import pytest

from tests.api.conftest import RouteFixture
from tests.core.actors import Agent
from tests.core.assertions import assert_error, assert_status, first
from tests.core.timeutil import at_local, ist_today, local_date
from tests.data.factories import unique_city

pytestmark = [pytest.mark.api, pytest.mark.regression, allure.feature("Search")]


def prices(body: dict) -> list[float]:
    return [item["price"] for item in body["items"]]


# ----------------------------------------------------------------------------- flights


@allure.story("Flight search")
def test_seeded_route_returns_bookable_flights(demo_agent_client) -> None:
    day = ist_today() + timedelta(days=7)
    body = assert_status(
        demo_agent_client.search_flights(
            origin="DEL", destination="BOM", departure_date=day.isoformat()
        ),
        200,
    )
    assert body["total"] >= 3
    for item in body["items"]:
        assert (item["origin"], item["destination"]) == ("DEL", "BOM")
        assert item["departure_local"].startswith(day.isoformat())
        assert item["seats_available"] >= 1
        assert item["currency"] == "INR"


@allure.story("Flight search")
def test_search_is_case_insensitive_on_airport_codes(agent: Agent, route_flights) -> None:
    params = route_flights.search()
    params.update(
        origin=route_flights.origin.lower(), destination=route_flights.destination.lower()
    )
    assert assert_status(agent.client.search_flights(**params), 200)["total"] == 3


@allure.story("Sort and filter")
@pytest.mark.parametrize(
    ("sort", "expected_prices"),
    [
        ("price_asc", [5000.0, 6000.0, 7000.0]),
        ("price_desc", [7000.0, 6000.0, 5000.0]),
        ("departure", [7000.0, 5000.0, 6000.0]),
        ("duration", [5000.0, 6000.0, 7000.0]),
    ],
)
def test_flight_sort_orders(
    agent: Agent, route_flights: RouteFixture, sort: str, expected_prices: list[float]
) -> None:
    body = assert_status(agent.client.search_flights(**route_flights.search(sort=sort)), 200)
    assert prices(body) == expected_prices


@allure.story("Sort and filter")
@pytest.mark.parametrize(
    ("filters", "expected_prices"),
    [
        ({"max_price": 6000}, [5000.0, 6000.0]),
        ({"max_price": 4999}, []),
        ({"airline": "AlphaAir"}, [6000.0, 7000.0]),
        ({"airline": "alphaair", "max_price": 6500}, [6000.0]),
    ],
)
def test_flight_filters(
    agent: Agent, route_flights: RouteFixture, filters: dict, expected_prices: list[float]
) -> None:
    body = assert_status(agent.client.search_flights(**route_flights.search(**filters)), 200)
    assert prices(body) == expected_prices
    assert body["total"] == len(expected_prices)


@allure.story("Pagination")
@pytest.mark.catches("BUG-09")
def test_pages_cover_every_result_exactly_once(agent: Agent, route_flights: RouteFixture) -> None:
    first = assert_status(agent.client.search_flights(**route_flights.search(page_size=2)), 200)
    assert (first["total"], first["total_pages"], len(first["items"])) == (3, 2, 2)
    second = assert_status(
        agent.client.search_flights(**route_flights.search(page_size=2, page=2)), 200
    )
    assert len(second["items"]) == 1, "last page must hold the remaining result"
    seen = [f["id"] for f in first["items"] + second["items"]]
    assert sorted(seen) == sorted(f["id"] for f in route_flights.flights)


@allure.story("Pagination")
@pytest.mark.catches("BUG-09")
def test_single_page_returns_all_results(agent: Agent, route_flights: RouteFixture) -> None:
    body = assert_status(agent.client.search_flights(**route_flights.search()), 200)
    assert len(body["items"]) == body["total"] == 3


@allure.story("Pagination")
def test_page_past_the_end_is_empty(agent: Agent, route_flights: RouteFixture) -> None:
    body = assert_status(agent.client.search_flights(**route_flights.search(page=5)), 200)
    assert body["items"] == [] and body["total"] == 3


@allure.story("Availability")
def test_flights_without_enough_seats_are_hidden(agent: Agent, flight_factory) -> None:
    flight = flight_factory(seats=2)
    day = local_date(flight["depart_at"]).isoformat()
    params = {
        "origin": flight["origin"],
        "destination": flight["destination"],
        "departure_date": day,
    }
    assert assert_status(agent.client.search_flights(**params, adults=2), 200)["total"] == 1
    assert assert_status(agent.client.search_flights(**params, adults=3), 200)["total"] == 0


@allure.story("Availability")
def test_departed_flights_are_not_offered(agent: Agent, route_flights: RouteFixture) -> None:
    """Time travel with X-Mock-Now: at 13:00 local only the 21:00 departure is still ahead."""
    at = at_local(route_flights.day, "13:00")
    body = assert_status(agent.client.search_flights(at=at, **route_flights.search()), 200)
    assert prices(body) == [6000.0]


@allure.story("Round trip")
def test_return_date_adds_return_flights(
    agent: Agent, route_flights: RouteFixture, flight_factory
) -> None:
    back_day = route_flights.day + timedelta(days=3)
    flight_factory(
        route=(route_flights.destination, route_flights.origin),
        depart_at=at_local(back_day, "09:00"),
    )
    body = assert_status(
        agent.client.search_flights(**route_flights.search(return_date=back_day.isoformat())), 200
    )
    assert len(body["return_flights"]) == 1
    assert body["return_flights"][0]["origin"] == route_flights.destination


@allure.story("Round trip")
def test_same_day_return_is_allowed(agent: Agent, route_flights: RouteFixture) -> None:
    params = route_flights.search(return_date=route_flights.day.isoformat())
    assert assert_status(agent.client.search_flights(**params), 200)["return_flights"] == []


@allure.story("Round trip")
@pytest.mark.negative
@pytest.mark.catches("BUG-05")
def test_return_before_departure_is_rejected(agent: Agent, route_flights: RouteFixture) -> None:
    params = route_flights.search(return_date=(route_flights.day - timedelta(days=1)).isoformat())
    error = assert_error(agent.client.search_flights(**params), 422, "VALIDATION_ERROR")
    assert error["details"][0]["field"] == "return_date"


@allure.story("Validation")
@pytest.mark.negative
@pytest.mark.parametrize(
    ("override", "field"),
    [
        pytest.param({"destination": "{origin}"}, "destination", id="same-origin-destination"),
        pytest.param({"origin": "D1L"}, "origin", id="non-alpha-iata"),
        pytest.param({"origin": "DELH"}, "origin", id="four-letter-iata"),
        pytest.param({"departure_date": "{yesterday}"}, "departure_date", id="past-date"),
        pytest.param({"departure_date": "2026-02-30"}, "departure_date", id="impossible-date"),
        pytest.param({"adults": 0}, "adults", id="no-adults"),
        pytest.param({"adults": 5, "children": 5}, "adults", id="ten-seated-passengers"),
        pytest.param({"adults": 10}, "adults", id="adults-over-max"),
        pytest.param({"children": -1}, "children", id="negative-children"),
        pytest.param({"page": 0}, "page", id="page-zero"),
        pytest.param({"page_size": 51}, "page_size", id="page-size-over-max"),
        pytest.param({"sort": "cheapest"}, "sort", id="unknown-sort"),
        pytest.param({"max_price": 0}, "max_price", id="zero-max-price"),
    ],
)
def test_flight_search_validation(
    agent: Agent, route_flights: RouteFixture, override: dict, field: str
) -> None:
    params = route_flights.search()
    yesterday = (ist_today() - timedelta(days=1)).isoformat()
    params.update(
        {
            k: str(v).format(origin=route_flights.origin, yesterday=yesterday)
            for k, v in override.items()
        }
    )
    error = assert_error(agent.client.search_flights(**params), 422, "VALIDATION_ERROR")
    assert error["details"][0]["field"] == field


@allure.story("Validation")
@pytest.mark.negative
@pytest.mark.catches("BUG-08")
def test_search_rejects_more_infants_than_adults(agent: Agent, route_flights) -> None:
    params = route_flights.search(adults=1, infants=2)
    assert_error(agent.client.search_flights(**params), 422, "VALIDATION_ERROR")


@pytest.mark.negative
def test_search_requires_login(booking_api, route_flights: RouteFixture) -> None:
    assert_error(booking_api.search_flights(**route_flights.search()), 401, "UNAUTHORIZED")


# ----------------------------------------------------------------------------- hotels


def hotel_params(city: str, nights: int = 2, **extra) -> dict:
    check_in = ist_today() + timedelta(days=10)
    return {
        "city": city,
        "check_in": check_in.isoformat(),
        "check_out": (check_in + timedelta(days=nights)).isoformat(),
        **extra,
    }


@pytest.fixture
def city_hotels(hotel_factory) -> tuple[str, list[dict]]:
    city = unique_city()
    hotels = [
        hotel_factory(city=city, name="Budget Inn", stars=2, price_per_night=2500, rooms=5),
        hotel_factory(city=city, name="Grand Palace", stars=5, price_per_night=9000, rooms=1),
        hotel_factory(city=city, name="Comfort Stay", stars=3, price_per_night=4000, rooms=5),
    ]
    return city, hotels


@allure.story("Hotel search")
def test_seeded_city_returns_hotels_with_stay_price(demo_agent_client) -> None:
    body = assert_status(demo_agent_client.search_hotels(**hotel_params("DXB", nights=3)), 200)
    assert body["total"] == 3
    for hotel in body["items"]:
        assert hotel["nights"] == 3
        assert hotel["total_price"] == round(hotel["price_per_night"] * 3, 2)
        assert hotel["international"] is True


@allure.story("Hotel search")
@pytest.mark.parametrize(
    ("extra", "expected_names"),
    [
        ({"sort": "price_asc"}, ["Budget Inn", "Comfort Stay", "Grand Palace"]),
        ({"sort": "price_desc"}, ["Grand Palace", "Comfort Stay", "Budget Inn"]),
        ({"sort": "stars_desc"}, ["Grand Palace", "Comfort Stay", "Budget Inn"]),
        ({"min_stars": 3}, ["Comfort Stay", "Grand Palace"]),
        ({"max_price": 4000}, ["Budget Inn", "Comfort Stay"]),
        ({"rooms": 2, "adults": 2}, ["Budget Inn", "Comfort Stay"]),
    ],
)
def test_hotel_sort_and_filters(
    agent: Agent, city_hotels, extra: dict, expected_names: list[str]
) -> None:
    city, _ = city_hotels
    body = assert_status(agent.client.search_hotels(**hotel_params(city, **extra)), 200)
    assert [h["name"] for h in body["items"]] == expected_names


@allure.story("Hotel search")
def test_hotel_total_price_scales_with_rooms_and_nights(agent: Agent, city_hotels) -> None:
    city, _ = city_hotels
    body = assert_status(
        agent.client.search_hotels(
            **hotel_params(city, nights=4, rooms=2, adults=2, max_price=2500)
        ),
        200,
    )
    hotel = first(body["items"], f"hotel in {city} at max_price 2500")
    assert hotel["total_price"] == 2500 * 4 * 2


@allure.story("Pagination")
@pytest.mark.catches("BUG-09")
def test_hotel_pagination_keeps_last_result(agent: Agent, city_hotels) -> None:
    city, hotels = city_hotels
    seen = []
    for page in (1, 2):
        body = assert_status(
            agent.client.search_hotels(**hotel_params(city, page=page, page_size=2)), 200
        )
        seen += [h["id"] for h in body["items"]]
    assert sorted(seen) == sorted(h["id"] for h in hotels)


@allure.story("Validation")
@pytest.mark.negative
@pytest.mark.parametrize(
    ("override", "field"),
    [
        pytest.param({"check_out": "{check_in}"}, "check_out", id="zero-nights"),
        pytest.param({"check_out": "{before}"}, "check_out", id="checkout-before-checkin"),
        pytest.param({"check_out": "{too_long}"}, "check_out", id="over-30-nights"),
        pytest.param({"check_in": "{yesterday}"}, "check_in", id="past-check-in"),
        pytest.param({"rooms": 0}, "rooms", id="zero-rooms"),
        pytest.param({"adults": 4, "rooms": 1}, "adults", id="four-adults-one-room"),
        pytest.param({"city": "GO"}, "city", id="bad-city-code"),
        pytest.param({"sort": "rating"}, "sort", id="unknown-sort"),
    ],
)
def test_hotel_search_validation(agent: Agent, override: dict, field: str) -> None:
    params = hotel_params("GOI")
    check_in = ist_today() + timedelta(days=10)
    values = {
        "check_in": check_in.isoformat(),
        "before": (check_in - timedelta(days=1)).isoformat(),
        "too_long": (check_in + timedelta(days=31)).isoformat(),
        "yesterday": (ist_today() - timedelta(days=1)).isoformat(),
    }
    params.update({k: str(v).format(**values) for k, v in override.items()})
    error = assert_error(agent.client.search_hotels(**params), 422, "VALIDATION_ERROR")
    assert error["details"][0]["field"] == field


@allure.story("Hotel search")
def test_unknown_city_returns_empty_state(agent: Agent) -> None:
    body = assert_status(agent.client.search_hotels(**hotel_params(unique_city())), 200)
    assert body == {"page": 1, "page_size": 10, "total": 0, "total_pages": 0, "items": []}
