"""What the agent sees when things go wrong: bad login, no results, supplier down, no money,
missing passport, expired session."""

from datetime import date, timedelta

import allure
import pytest

from tests.core.assertions import assert_status
from tests.core.timeutil import at_local, ist_today
from tests.data.factories import flight_booking, unique_route
from tests.ui.pages.pages import BookingsPage, LoginPage, SearchPage

pytestmark = [
    pytest.mark.ui,
    pytest.mark.regression,
    pytest.mark.negative,
    allure.feature("Agent portal (UI)"),
]

TRAVEL_DAY = ist_today() + timedelta(days=11)
ADULT_DOB = date(1988, 2, 3)


@allure.story("Login")
@pytest.mark.parametrize(
    ("use_wrong", "description"),
    [("password", "wrong password"), ("email", "unknown email")],
)
def test_bad_credentials_show_an_error(login_page: LoginPage, agent, use_wrong, description):
    email = "nobody@agents.example.com" if use_wrong == "email" else agent.email
    password = "Wrong!Pass1" if use_wrong == "password" else agent.password
    login_page.submit(email, password)
    assert "INVALID_CREDENTIALS" in login_page.error()
    assert login_page.driver.current_url.endswith("/login")


@allure.story("Login")
def test_protected_page_redirects_to_login(driver, frontend_url) -> None:
    driver.get(frontend_url + "/bookings")
    LoginPage(driver, frontend_url).wait_loaded()
    assert driver.current_url.endswith("/login")


@allure.story("Login")
def test_log_out_ends_the_session(signed_in, agent, driver, frontend_url) -> None:
    signed_in(agent).nav.log_out()
    driver.get(frontend_url + "/wallet")
    LoginPage(driver, frontend_url).wait_loaded()


@allure.story("Login")
def test_expired_token_sends_agent_back_to_login(signed_in, agent, driver, frontend_url):
    search = signed_in(agent)
    driver.execute_script("localStorage.setItem('triptest.token', 'not-a-valid-token')")
    search.nav.click("nav-bookings")
    LoginPage(driver, frontend_url).wait_loaded()


@allure.story("Search")
def test_no_flights_shows_empty_state(signed_in, agent) -> None:
    search = signed_in(agent)
    assert search.search_flights(*unique_route(), TRAVEL_DAY) == "results-empty"
    assert "No results" in search.empty_message()


@allure.story("Search")
def test_supplier_outage_shows_error_banner(
    signed_in, agent, flight_factory, supplier_behaviour
) -> None:
    flight = flight_factory(depart_at=at_local(TRAVEL_DAY, "08:00"))
    supplier_behaviour("error_500", f"{flight['origin']}-{flight['destination']}")
    search = signed_in(agent)
    assert search.search_flights(flight["origin"], flight["destination"], TRAVEL_DAY) == (
        "results-error"
    )
    assert "SUPPLIER_ERROR" in search.error()


@allure.story("Search")
def test_slow_supplier_shows_loading_state(
    signed_in, agent, flight_factory, supplier_behaviour
) -> None:
    flight = flight_factory(depart_at=at_local(TRAVEL_DAY, "08:30"))
    supplier_behaviour("slow", f"{flight['origin']}-{flight['destination']}", delay_seconds=2)
    search = signed_in(agent)
    search.fill("search-origin", flight["origin"])
    search.fill("search-destination", flight["destination"])
    search.set_input("search-departure-date", TRAVEL_DAY.isoformat())
    search.click("search-submit")
    assert "Searching" in search.text("results-loading")
    assert search.wait_for_any(*SearchPage.OUTCOMES) == "results-list"


@allure.story("Booking")
def test_insufficient_balance_is_explained(signed_in, agent_factory, flight_factory) -> None:
    agent = agent_factory(balance=1000)
    flight = flight_factory(depart_at=at_local(TRAVEL_DAY, "11:00"), price=4000)
    search = signed_in(agent)
    search.search_flights(flight["origin"], flight["destination"], TRAVEL_DAY)

    booking_page = search.select(flight["id"]).fill_passenger(0, "Neha", "Rao", ADULT_DOB)
    assert booking_page.confirm() == "booking-error"

    assert "INSUFFICIENT_FUNDS" in booking_page.error()
    assert assert_status(agent.client.wallet(), 200)["balance"] == 1000


@allure.story("Booking")
def test_sold_out_while_filling_the_form(signed_in, agent, agent_factory, flight_factory) -> None:
    flight = flight_factory(depart_at=at_local(TRAVEL_DAY, "12:00"), seats=1)
    search = signed_in(agent)
    search.search_flights(flight["origin"], flight["destination"], TRAVEL_DAY)
    booking_page = search.select(flight["id"]).fill_passenger(0, "Neha", "Rao", ADULT_DOB)

    with allure.step("another agent takes the last seat"):
        assert_status(agent_factory().client.create_booking(flight_booking(flight)), 201)

    assert booking_page.confirm() == "booking-error"
    assert "SOLD_OUT" in booking_page.error()


@allure.story("Booking")
def test_international_flight_requires_passport(signed_in, agent, flight_factory) -> None:
    flight = flight_factory(
        depart_at=at_local(TRAVEL_DAY, "13:00"), destination_tz="Asia/Dubai", international=True
    )
    search = signed_in(agent)
    search.search_flights(flight["origin"], flight["destination"], TRAVEL_DAY)
    booking_page = search.select(flight["id"]).fill_passenger(0, "Kiran", "Das", ADULT_DOB)

    booking_page.click("booking-submit")

    assert booking_page.field_is_missing("pax-0-passport-number")
    assert not booking_page.is_visible("booking-success")
    assert assert_status(agent.client.list_bookings(), 200)["total"] == 0


@allure.story("History")
def test_new_agent_sees_empty_history(signed_in, agent, driver, frontend_url) -> None:
    signed_in(agent)
    history = BookingsPage(driver, frontend_url).open()
    assert "No bookings yet" in history.empty_message()
