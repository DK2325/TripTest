"""Assertion helpers with failure messages that include the response body."""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import requests


def first[T](items: Sequence[T], what: str) -> T:
    """items[0], failing as an assertion with context instead of an IndexError.

    An empty list here is a product outcome (nothing found, a result dropped), so it must be
    reported as a failed check ("expected at least 1 flight for DEL-DXB on 2027-01-17, got 0"),
    not as a broken test.
    """
    assert items, f"expected at least 1 {what}, got 0"
    return items[0]


def present[T](value: T | None, what: str) -> T:
    """A lookup that may return None (a DB row), failing as an assertion when it is missing."""
    assert value is not None, f"expected {what} to exist, found none"
    return value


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
