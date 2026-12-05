"""HTTP clients against an httpx MockTransport: no network, but real request/response parsing.
Proves each transport failure becomes the right typed error."""

import json
from collections.abc import Callable

import allure
import httpx
import pytest

from booking_service.clients import SupplierClient, WalletClient
from common.errors import APIError
from tests.data.mock_data import MOCK_DIR, load_mock

pytestmark = [pytest.mark.unit, allure.feature("Service clients (unit)")]

Handler = Callable[[httpx.Request], httpx.Response]


def supplier_with(handler: Handler) -> SupplierClient:
    client = SupplierClient("http://supplier.test", "key", timeout=1)
    client._http = httpx.Client(
        base_url="http://supplier.test",
        headers=client._http.headers,
        transport=httpx.MockTransport(handler),
    )
    return client


def wallet_with(handler: Handler) -> WalletClient:
    client = WalletClient("http://wallet.test", "token", timeout=1)
    client._http = httpx.Client(
        base_url="http://wallet.test",
        headers=client._http.headers,
        transport=httpx.MockTransport(handler),
    )
    return client


def raise_(exc: Exception) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc

    return handler


def test_quote_is_parsed() -> None:
    supplier = supplier_with(lambda r: httpx.Response(200, json=load_mock("supplier_quote_ok")))
    quote = supplier.quote("FL-TF4F5066818", 2)
    assert quote.unit_price == 13200.0
    assert quote.item.kind == "flight"


def test_request_carries_api_key_and_body() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.headers["X-Api-Key"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=load_mock("supplier_quote_ok"))

    supplier_with(handler).quote("FL-1", 3)
    assert seen == {"key": "key", "body": {"quantity": 3}}


@pytest.mark.parametrize(
    ("handler", "status", "code"),
    [
        pytest.param(raise_(httpx.ReadTimeout("slow")), 504, "SUPPLIER_TIMEOUT", id="timeout"),
        pytest.param(
            raise_(httpx.ConnectError("refused")),
            502,
            "SUPPLIER_UNAVAILABLE",
            id="connection-refused",
        ),
        pytest.param(
            lambda r: httpx.Response(500, json=load_mock("supplier_error_500")),
            502,
            "SUPPLIER_ERROR",
            id="http-500",
        ),
        pytest.param(
            lambda r: httpx.Response(
                200,
                text=(MOCK_DIR / "supplier_malformed.txt").read_text(),
                headers={"content-type": "application/json"},
            ),
            502,
            "SUPPLIER_BAD_RESPONSE",
            id="truncated-json",
        ),
        pytest.param(
            lambda r: httpx.Response(200, json={"item_id": "FL-1"}),
            502,
            "SUPPLIER_BAD_RESPONSE",
            id="missing-fields",
        ),
        pytest.param(
            lambda r: httpx.Response(409, json=load_mock("supplier_reserve_sold_out")),
            409,
            "SOLD_OUT",
            id="sold-out-passthrough",
        ),
    ],
)
def test_supplier_failures_map_to_typed_errors(handler: Handler, status: int, code: str) -> None:
    with pytest.raises(APIError) as excinfo:
        supplier_with(handler).quote("FL-1", 1)
    assert (excinfo.value.status, excinfo.value.code) == (status, code)


def test_reserve_rejects_non_json_success() -> None:
    supplier = supplier_with(lambda r: httpx.Response(200, text="OK"))
    with pytest.raises(APIError) as excinfo:
        supplier.reserve("FL-1", 1, "TC1")
    assert excinfo.value.code == "SUPPLIER_BAD_RESPONSE"


def test_wallet_insufficient_funds_keeps_details() -> None:
    body = load_mock("wallet_insufficient_funds")
    wallet = wallet_with(lambda r: httpx.Response(402, json=body))
    with pytest.raises(APIError) as excinfo:
        wallet.debit("AG1", 999999, "TC2", "TC2", "x")
    assert excinfo.value.code == "INSUFFICIENT_FUNDS"
    assert excinfo.value.details == body["error"]["details"]


def test_wallet_timeout() -> None:
    wallet = wallet_with(raise_(httpx.ReadTimeout("slow")))
    with pytest.raises(APIError) as excinfo:
        wallet.refund("AG1", 10, "TC3:CANCEL", "TC3", "x")
    assert (excinfo.value.status, excinfo.value.code) == (504, "WALLET_TIMEOUT")
