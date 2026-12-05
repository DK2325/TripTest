"""End-to-end agent journey through the browser:
login -> search -> book -> history -> cancel -> wallet refunded.

Data is set up through the API; every UI outcome is cross-checked against the API, so a test
cannot pass on a screen that shows the right thing for the wrong reason.
"""

from datetime import date, timedelta

import allure
import pytest

from tests.core.assertions import assert_status
from tests.core.timeutil import at_local, ist_today
from tests.data.factories import flight_booking, unique_route
from tests.ui.pages.pages import LoginPage

pytestmark = [pytest.mark.ui, pytest.mark.regression, allure.feature("Agent portal (UI)")]

TRAVEL_DAY = ist_today() + timedelta(days=10)
ADULT_DOB = date(1990, 5, 17)


@allure.story("Book and cancel a flight")
@allure.severity(allure.severity_level.BLOCKER)
@pytest.mark.smoke
def test_book_search_cancel_and_get_refunded(
    login_page: LoginPage, agent_factory, flight_factory
) -> None:
    agent = agent_factory(balance=50_000)
    flight = flight_factory(depart_at=at_local(TRAVEL_DAY, "09:15"), price=6500)

    search = login_page.log_in(agent.email, agent.password)
    assert search.nav.agent_name() == agent.name

    assert search.search_flights(flight["origin"], flight["destination"], TRAVEL_DAY) == (
        "results-list"
    )
    assert search.result(flight["id"]).price_text == "₹6,500.00"

    booking_page = search.select(flight["id"])
    assert booking_page.summary_total() == "₹6,500.00"
    booking_page.fill_passenger(0, "Asha", "Verma", ADULT_DOB)
    assert booking_page.confirm() == "booking-success"
    booking_id, charged = booking_page.confirmation()
    assert charged == "₹6,500.00"

    with allure.step("API agrees: booking confirmed, wallet debited"):
        api_booking = assert_status(agent.client.get_booking(booking_id), 200)
        assert api_booking["status"] == "CONFIRMED"
        assert api_booking["passengers"][0]["first_name"] == "Asha"
        assert assert_status(agent.client.wallet(), 200)["balance"] == 43_500

    history = booking_page.go_to_history()
    assert history.status(booking_id) == "CONFIRMED"

    dialog = history.open_cancel(booking_id)
    assert dialog.percentage() == "100%"
    assert dialog.amount() == "₹6,500.00"
    history = dialog.confirm()
    assert booking_id in history.notice()
    history.wait_text(f"booking-status-{booking_id}", "CANCELLED")
    assert "₹6,500.00" in history.refund_text(booking_id)
    assert not history.can_cancel(booking_id)

    wallet = history.nav.go_to_wallet()
    assert wallet.balance() == 50_000
    assert wallet.transaction_types()[:2] == ["REFUND", "DEBIT"]


@allure.story("Fare change during booking")
def test_agent_accepts_a_changed_fare(signed_in, agent, flight_factory, supplier_behaviour):
    flight = flight_factory(depart_at=at_local(TRAVEL_DAY, "14:00"), price=5000)
    search = signed_in(agent)
    search.search_flights(flight["origin"], flight["destination"], TRAVEL_DAY)
    supplier_behaviour("price_changed", flight["id"])  # re-priced after the search

    booking_page = search.select(flight["id"]).fill_passenger(0, "Ravi", "Iyer", ADULT_DOB)
    assert booking_page.confirm() == "fare-change-dialog"
    assert booking_page.fare_change() == ("₹5,000.00", "₹5,600.00", "₹5,600.00")

    assert booking_page.accept_new_fare() == "booking-success"
    booking_id, charged = booking_page.confirmation()
    assert charged == "₹5,600.00"
    assert assert_status(agent.client.get_booking(booking_id), 200)["unit_price"] == 5600


@allure.story("Fare change during booking")
@pytest.mark.negative
def test_declining_a_changed_fare_books_nothing(
    signed_in, agent, flight_factory, supplier_behaviour
) -> None:
    flight = flight_factory(depart_at=at_local(TRAVEL_DAY, "16:00"), price=5000)
    supplier_behaviour("price_changed", flight["id"])
    search = signed_in(agent)
    search.search_flights(flight["origin"], flight["destination"], TRAVEL_DAY)

    booking_page = search.select(flight["id"]).fill_passenger(0, "Ravi", "Iyer", ADULT_DOB)
    assert booking_page.confirm() == "fare-change-dialog"
    booking_page.decline_new_fare()

    assert "FARE_DECLINED" in booking_page.error()
    assert assert_status(agent.client.list_bookings(), 200)["total"] == 0


@allure.story("Refund preview")
def test_last_minute_cancellation_previews_no_refund(signed_in, agent, flight_factory) -> None:
    flight = flight_factory(hours_ahead=12)
    booking = assert_status(agent.client.create_booking(flight_booking(flight)), 201)
    history = signed_in(agent).nav.go_to_bookings()

    dialog = history.open_cancel(booking["id"])
    assert dialog.percentage() == "0%"
    assert dialog.amount() == "₹0.00"
    history = dialog.dismiss()

    assert history.status(booking["id"]) == "CONFIRMED"


@allure.story("Pagination")
def test_results_are_paged_five_at_a_time(signed_in, agent, flight_factory) -> None:
    route = unique_route()
    created = [
        flight_factory(route=route, depart_at=at_local(TRAVEL_DAY, f"{6 + hour:02d}:00"))
        for hour in range(7)
    ]
    search = signed_in(agent)
    search.search_flights(*route, TRAVEL_DAY)
    first_page = [card.item_id for card in search.results()]
    assert search.page_info() == "Page 1 of 2"

    search.next_page()

    second_page = [card.item_id for card in search.results()]
    assert len(first_page) == 5 and len(second_page) == 2
    assert sorted(first_page + second_page) == sorted(f["id"] for f in created)


@allure.story("Time zones")
def test_red_eye_shows_next_day_arrival_badge(signed_in, agent, flight_factory) -> None:
    flight = flight_factory(
        depart_at=at_local(TRAVEL_DAY, "22:30"),
        destination_tz="Asia/Dubai",
        duration_minutes=225,
        international=True,
    )
    search = signed_in(agent)
    search.search_flights(flight["origin"], flight["destination"], TRAVEL_DAY)
    assert search.result(flight["id"]).has_day_offset
