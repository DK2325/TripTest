"""Unit-test wiring: real BookingService, mocked network clients, in-memory repository.

Mock data comes from tests/data/mock_json, which the contract suite validates against the
consumer schemas, so these mocks are known to look like real supplier/wallet responses.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

from booking_service.clients import SupplierClient, SupplierQuote, WalletClient
from booking_service.logic import BookingService
from booking_service.schemas import BookingCreate
from tests.data.factories import flight_booking
from tests.data.mock_data import load_mock
from tests.unit.fakes import InMemoryBookingRepository

# The mock flight (supplier_quote_ok.json) departs 2027-01-15T17:00Z: 5 days 17 hours after NOW.
NOW = datetime(2027, 1, 10, 0, 0, tzinfo=UTC)
AGENT = "AGUNIT001"


@pytest.fixture(autouse=True)
def _clean_build(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit tests describe correct behaviour; bug switches are opted into explicitly."""
    monkeypatch.setenv("BUG_MODE", "false")
    monkeypatch.delenv("BUGS", raising=False)


@dataclass
class Harness:
    service: BookingService
    repo: InMemoryBookingRepository
    supplier: MagicMock
    wallet: MagicMock


def quote(name: str = "supplier_quote_ok", **overrides: Any) -> SupplierQuote:
    data = load_mock(name)
    data.update(overrides)
    return SupplierQuote.model_validate(data)


def flight_request(
    adults: int = 1, children: int = 0, infants: int = 0, **overrides: Any
) -> BookingCreate:
    item = load_mock("supplier_quote_ok")["item"]
    body = flight_booking(item, adults=adults, children=children, infants=infants, **overrides)
    return BookingCreate.model_validate(body)


@pytest.fixture
def harness(mocker: MockerFixture) -> Harness:
    supplier = mocker.create_autospec(SupplierClient, instance=True)
    wallet = mocker.create_autospec(WalletClient, instance=True)
    supplier.quote.return_value = quote()
    wallet.debit.return_value = load_mock("wallet_debit_ok")
    wallet.refund.return_value = load_mock("wallet_refund_ok")
    repo = InMemoryBookingRepository()
    return Harness(BookingService(repo, supplier, wallet), repo, supplier, wallet)
