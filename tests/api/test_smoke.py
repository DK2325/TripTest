"""Smoke suite: is the platform up and can an agent complete the money path?

Budget: < 30s. Run on every push before anything slower.
"""

from datetime import timedelta

import allure
import pytest
import requests

from tests.core.actors import Agent
from tests.core.assertions import assert_money, assert_status
from tests.core.config import TestConfig
from tests.core.timeutil import ist_today
from tests.data.factories import flight_booking

pytestmark = [pytest.mark.smoke, pytest.mark.api, allure.feature("Smoke")]


@pytest.mark.parametrize("client_fixture", ["booking_api", "wallet_api", "supplier_api"])
def test_service_is_healthy(client_fixture: str, request: pytest.FixtureRequest) -> None:
    client = request.getfixturevalue(client_fixture)
    body = assert_status(client.health(), 200)
    assert body["status"] == "ok"


def test_portal_is_served(config: TestConfig) -> None:
    response = requests.get(config.frontend_url, timeout=10)
    assert response.status_code == 200
    assert '<div id="root">' in response.text


@allure.severity(allure.severity_level.BLOCKER)
def test_demo_agent_can_log_in(booking_api, config: TestConfig) -> None:
    body = assert_status(booking_api.login(config.demo_email, config.demo_password), 200)
    assert body["token_type"] == "bearer"
    assert body["agent"]["email"] == config.demo_email


def test_seeded_flights_are_searchable(demo_agent_client) -> None:
    day = ist_today() + timedelta(days=5)
    response = demo_agent_client.search_flights(
        origin="DEL", destination="BOM", departure_date=day.isoformat()
    )
    assert assert_status(response, 200)["total"] >= 1


def test_seeded_hotels_are_searchable(demo_agent_client) -> None:
    day = ist_today() + timedelta(days=5)
    response = demo_agent_client.search_hotels(
        city="GOI", check_in=day.isoformat(), check_out=(day + timedelta(days=2)).isoformat()
    )
    assert assert_status(response, 200)["total"] == 3


@allure.severity(allure.severity_level.BLOCKER)
def test_book_then_cancel_round_trip(agent: Agent, flight: dict) -> None:
    with allure.step("book one adult"):
        booking = assert_status(agent.client.create_booking(flight_booking(flight)), 201)
    assert booking["status"] == "CONFIRMED"
    balance = assert_status(agent.client.wallet(), 200)["balance"]
    assert_money(balance, agent.initial_balance - booking["total_amount"])

    with allure.step("cancel 10 days out: full refund"):
        cancelled = assert_status(agent.client.cancel(booking["id"]), 200)
    assert cancelled["status"] == "CANCELLED"
    assert_money(cancelled["refund_amount"], booking["total_amount"])
    assert_money(assert_status(agent.client.wallet(), 200)["balance"], agent.initial_balance)

    history = assert_status(agent.client.list_bookings(), 200)
    assert [b["id"] for b in history["items"]] == [booking["id"]]
