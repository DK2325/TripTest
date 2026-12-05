"""Provider contracts for the internal services (strict: unknown fields fail the build)."""

from datetime import timedelta

import allure
import pytest

from tests.core.assertions import assert_status
from tests.core.schema import assert_matches_schema
from tests.core.timeutil import ist_today
from tests.data.factories import unique_suffix

pytestmark = [pytest.mark.contract, pytest.mark.api, allure.feature("Contracts")]


@allure.story("supplier-service")
def test_supplier_search(supplier_api) -> None:
    day = (ist_today() + timedelta(days=4)).isoformat()
    assert_matches_schema(
        assert_status(supplier_api.search_flights("DEL", "DXB", day), 200), "supplier_flight_search"
    )
    assert_matches_schema(
        assert_status(supplier_api.search_hotels("GOI"), 200), "supplier_hotel_search"
    )


@allure.story("supplier-service")
def test_supplier_quote_for_flight_and_hotel(supplier_api, flight: dict, hotel_factory) -> None:
    assert_matches_schema(assert_status(supplier_api.quote(flight["id"], 2), 200), "supplier_quote")
    hotel = hotel_factory()
    assert_matches_schema(assert_status(supplier_api.quote(hotel["id"], 1), 200), "supplier_quote")


@allure.story("supplier-service")
def test_supplier_reserve_release_and_item(supplier_api, flight: dict) -> None:
    assert_matches_schema(
        assert_status(supplier_api.reserve(flight["id"], 1, "TCCT1"), 200), "supplier_inventory"
    )
    assert_matches_schema(
        assert_status(supplier_api.release(flight["id"], 1, "TCCT1"), 200), "supplier_inventory"
    )
    assert_matches_schema(
        assert_status(supplier_api.get_item(flight["id"]), 200), "supplier_flight"
    )


@allure.story("supplier-service")
def test_supplier_behaviour(supplier_api, flight: dict, supplier_behaviour) -> None:
    supplier_behaviour("slow", flight["id"], delay_seconds=0.1)
    assert_matches_schema(assert_status(supplier_api.behaviour(), 200), "supplier_behaviour")


@allure.story("wallet-service")
def test_wallet_endpoints(wallet_api) -> None:
    agent_id = f"AGC{unique_suffix(10).upper()}"
    assert_matches_schema(
        assert_status(wallet_api.create_wallet(agent_id, 500), 201), "wallet_wallet"
    )
    assert_matches_schema(assert_status(wallet_api.get_wallet(agent_id), 200), "wallet_wallet")
    debit = assert_status(wallet_api.debit(agent_id, 200, "TCCT2", "TCCT2"), 201)
    assert_matches_schema(debit, "wallet_transaction")
    refund = assert_status(wallet_api.refund(agent_id, 100, "TCCT2:R", "TCCT2"), 201)
    assert_matches_schema(refund, "wallet_transaction")
    assert_matches_schema(
        assert_status(wallet_api.transactions(agent_id), 200), "wallet_transaction_page"
    )


@allure.story("error envelope")
@pytest.mark.negative
@pytest.mark.parametrize(
    ("client_fixture", "call", "status"),
    [
        ("booking_api", lambda c: c.get("/auth/me"), 401),
        ("booking_api", lambda c: c.post("/auth/login", json={}), 422),
        ("booking_api", lambda c: c.get("/no-such-route"), 404),
        ("wallet_api", lambda c: c.get_wallet("AGMISSING"), 404),
        ("wallet_api", lambda c: c.post("/wallets/AGX/debit", json={"amount": -1}), 422),
        ("supplier_api", lambda c: c.quote("FL-MISSING"), 404),
        ("supplier_api", lambda c: c.set_behaviour("explode"), 422),
    ],
    ids=[
        "booking-401",
        "booking-422",
        "booking-404",
        "wallet-404",
        "wallet-422",
        "supplier-404",
        "supplier-422",
    ],
)
def test_every_service_uses_the_error_envelope(request, client_fixture, call, status) -> None:
    response = call(request.getfixturevalue(client_fixture))
    assert_matches_schema(assert_status(response, status), "error")
