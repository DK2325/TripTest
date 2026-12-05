"""Assertion helpers with failure messages that include the response body."""

from decimal import Decimal
from typing import Any

import requests


def assert_status(response: requests.Response, expected: int) -> Any:
    assert response.status_code == expected, (
        f"{response.request.method} {response.url}: expected HTTP {expected}, "
        f"got {response.status_code}\n{response.text[:2000]}"
    )
    return response.json() if response.content else None


def assert_error(response: requests.Response, status: int, code: str) -> dict[str, Any]:
    body = assert_status(response, status)
    assert isinstance(body, dict) and "error" in body, f"not an error envelope: {body}"
    assert body["error"]["code"] == code, f"expected error {code}, got {body['error']}"
    return body["error"]


def money(value: float | int | str | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def assert_money(
    actual: float | int | str | Decimal, expected: float | int | str | Decimal
) -> None:
    assert money(actual) == money(expected), f"amount {actual} != expected {expected}"
