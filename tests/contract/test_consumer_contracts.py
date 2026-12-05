"""Consumer-driven contracts: booking-service is the consumer of supplier-service and
wallet-service. The consumer schemas hold only the fields booking_service/clients.py reads
(tolerant reader: extra fields are fine, missing or retyped ones are not).

Each contract is checked against (1) the live provider and (2) the mock JSON our unit tests
feed into mocked clients, so mocks can never silently drift away from the real service.
"""

from datetime import timedelta

import allure
import pytest

from tests.core.assertions import assert_status
from tests.core.schema import assert_matches_schema
from tests.core.timeutil import ist_today
from tests.data.factories import unique_suffix
from tests.data.mock_data import load_mock

pytestmark = [
    pytest.mark.contract,
    allure.feature("Contracts"),
    allure.story("consumer-driven: booking-service"),
]


@pytest.mark.api
def test_supplier_satisfies_search_contracts(supplier_api) -> None:
    day = (ist_today() + timedelta(days=3)).isoformat()
    assert_matches_schema(
        assert_status(supplier_api.search_flights("BLR", "SIN", day), 200),
        "consumer_supplier_flight_search",
    )
    assert_matches_schema(
        assert_status(supplier_api.search_hotels("DXB"), 200), "consumer_supplier_hotel_search"
    )


@pytest.mark.api
def test_supplier_satisfies_quote_and_reserve_contracts(supplier_api, flight: dict) -> None:
    assert_matches_schema(
        assert_status(supplier_api.quote(flight["id"], 1), 200), "consumer_supplier_quote"
    )
    assert_matches_schema(
        assert_status(supplier_api.reserve(flight["id"], 1, "TCCDC1"), 200),
        "consumer_supplier_reserve",
    )


@pytest.mark.api
def test_supplier_errors_are_readable_by_consumer(
    supplier_api, flight: dict, supplier_behaviour
) -> None:
    supplier_behaviour("sold_out", flight["id"])
    assert_matches_schema(supplier_api.reserve(flight["id"], 1, "TCCDC2").json(), "consumer_error")


@pytest.mark.api
def test_wallet_satisfies_movement_contracts(wallet_api) -> None:
    agent_id = f"AGD{unique_suffix(10).upper()}"
    assert_status(wallet_api.create_wallet(agent_id, 1000), 201)
    assert_matches_schema(
        assert_status(wallet_api.get_wallet(agent_id), 200), "consumer_wallet_view"
    )
    for response in (
        wallet_api.debit(agent_id, 400, "TCD1", "TCD1"),
        wallet_api.refund(agent_id, 400, "TCD1:R", "TCD1"),
    ):
        assert_matches_schema(assert_status(response, 201), "consumer_wallet_movement")
    assert_matches_schema(
        wallet_api.debit(agent_id, 10**6, "TCD2", "TCD2").json(), "consumer_error"
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("mock_file", "contract"),
    [
        ("supplier_flight_search", "consumer_supplier_flight_search"),
        ("supplier_quote_ok", "consumer_supplier_quote"),
        ("supplier_quote_price_changed", "consumer_supplier_quote"),
        ("supplier_quote_sold_out", "consumer_supplier_quote"),
        ("supplier_reserve_ok", "consumer_supplier_reserve"),
        ("supplier_reserve_sold_out", "consumer_error"),
        ("supplier_error_500", "consumer_error"),
        ("wallet_debit_ok", "consumer_wallet_movement"),
        ("wallet_refund_ok", "consumer_wallet_movement"),
        ("wallet_insufficient_funds", "consumer_error"),
    ],
)
def test_mock_payloads_honour_the_contracts(mock_file: str, contract: str) -> None:
    assert_matches_schema(load_mock(mock_file), contract)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("mock_file", "contract"),
    [
        ("supplier_quote_ok", "supplier_quote"),
        ("supplier_hotel", "supplier_hotel"),
        ("wallet_debit_ok", "wallet_transaction"),
    ],
)
def test_mock_payloads_match_provider_schemas(mock_file: str, contract: str) -> None:
    assert_matches_schema(load_mock(mock_file), contract)
