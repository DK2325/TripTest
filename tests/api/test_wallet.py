"""Wallet: the agent-facing view (booking-service) and the internal wallet-service API."""

import allure
import pytest

from tests.core.actors import Agent, BookedTrip
from tests.core.assertions import assert_error, assert_money, assert_status, first
from tests.data.factories import unique_suffix

pytestmark = [pytest.mark.api, pytest.mark.regression, allure.feature("Wallet")]


# ----------------------------------------------------------------------------- portal view


@allure.story("Wallet view")
def test_new_agent_sees_opening_balance(agent: Agent) -> None:
    wallet = assert_status(agent.client.wallet(), 200)
    assert wallet == {"agent_id": agent.id, "balance": agent.initial_balance, "currency": "INR"}
    items = assert_status(agent.client.transactions(), 200)["items"]
    assert [(t["type"], t["amount"]) for t in items] == [("TOPUP", agent.initial_balance)]


@allure.story("Wallet view")
def test_booking_appears_as_debit_with_running_balance(booked_flight: BookedTrip) -> None:
    agent, booking = booked_flight.agent, booked_flight.booking
    items = assert_status(agent.client.transactions(), 200)["items"]
    latest = first(items, f"wallet transaction for agent {agent.id}")
    assert latest["type"] == "DEBIT"
    assert latest["booking_ref"] == booking["id"]
    assert_money(latest["amount"], booking["total_amount"])
    assert_money(latest["balance_after"], agent.initial_balance - booking["total_amount"])


@allure.story("Wallet view")
@pytest.mark.negative
def test_wallet_view_requires_login(booking_api) -> None:
    assert_error(booking_api.wallet(), 401, "UNAUTHORIZED")


# ----------------------------------------------------------------------------- internal API


@pytest.fixture
def wallet_id(wallet_api) -> str:
    agent_id = f"AGW{unique_suffix(10).upper()}"
    assert_status(wallet_api.create_wallet(agent_id, initial_balance=10_000), 201)
    return agent_id


@allure.story("Internal API")
def test_debit_reduces_balance(wallet_api, wallet_id: str) -> None:
    entry = assert_status(wallet_api.debit(wallet_id, 2500.5, "REF-1", "TCW1"), 201)
    assert (entry["type"], entry["amount"], entry["balance_after"]) == ("DEBIT", 2500.5, 7499.5)
    assert assert_status(wallet_api.get_wallet(wallet_id), 200)["balance"] == 7499.5


@allure.story("Internal API")
def test_debit_is_idempotent_on_reference(wallet_api, wallet_id: str) -> None:
    first = assert_status(wallet_api.debit(wallet_id, 1000, "REF-SAME", "TCW2"), 201)
    replay = wallet_api.debit(wallet_id, 1000, "REF-SAME", "TCW2")
    assert replay.status_code == 200
    assert replay.json()["id"] == first["id"]
    assert assert_status(wallet_api.get_wallet(wallet_id), 200)["balance"] == 9000


@allure.story("Internal API")
def test_refund_up_to_the_debited_amount(wallet_api, wallet_id: str) -> None:
    assert_status(wallet_api.debit(wallet_id, 4000, "TCW3", "TCW3"), 201)
    assert_status(wallet_api.refund(wallet_id, 1500, "TCW3:R1", "TCW3"), 201)
    assert_status(wallet_api.refund(wallet_id, 2500, "TCW3:R2", "TCW3"), 201)
    assert assert_status(wallet_api.get_wallet(wallet_id), 200)["balance"] == 10_000


@allure.story("Internal API")
@pytest.mark.negative
def test_refund_cannot_exceed_debit(wallet_api, wallet_id: str) -> None:
    assert_status(wallet_api.debit(wallet_id, 4000, "TCW4", "TCW4"), 201)
    error = assert_error(
        wallet_api.refund(wallet_id, 4000.01, "TCW4:R", "TCW4"), 409, "REFUND_EXCEEDS_DEBIT"
    )
    assert error["details"] == {"debited": 4000.0, "already_refunded": 0.0}


@allure.story("Internal API")
@pytest.mark.negative
def test_insufficient_funds(wallet_api, wallet_id: str) -> None:
    assert_error(wallet_api.debit(wallet_id, 10_000.01, "REF-BIG"), 402, "INSUFFICIENT_FUNDS")


@allure.story("Internal API")
def test_debit_of_entire_balance_is_allowed(wallet_api, wallet_id: str) -> None:
    assert assert_status(wallet_api.debit(wallet_id, 10_000, "REF-ALL"), 201)["balance_after"] == 0


@allure.story("Internal API")
@pytest.mark.negative
@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"amount": 0, "reference": "R"}, id="zero-amount"),
        pytest.param({"amount": -5, "reference": "R"}, id="negative-amount"),
        pytest.param({"amount": 10}, id="missing-reference"),
        pytest.param({"amount": "ten", "reference": "R"}, id="non-numeric-amount"),
    ],
)
def test_money_movement_validation(wallet_api, wallet_id: str, body: dict) -> None:
    response = wallet_api.post(f"/wallets/{wallet_id}/debit", json=body)
    assert_error(response, 422, "VALIDATION_ERROR")


@allure.story("Internal API")
@pytest.mark.negative
def test_refund_requires_booking_ref(wallet_api, wallet_id: str) -> None:
    assert_error(wallet_api.refund(wallet_id, 10, "R-NOREF"), 422, "VALIDATION_ERROR")


@allure.story("Internal API")
@pytest.mark.negative
def test_unknown_wallet_is_404(wallet_api) -> None:
    assert_error(wallet_api.get_wallet("AGNOPE"), 404, "WALLET_NOT_FOUND")
    assert_error(wallet_api.debit("AGNOPE", 1, "R"), 404, "WALLET_NOT_FOUND")


@allure.story("Internal API")
@pytest.mark.negative
def test_duplicate_wallet_is_409(wallet_api, wallet_id: str) -> None:
    assert_error(wallet_api.create_wallet(wallet_id), 409, "WALLET_EXISTS")


@allure.story("Internal API")
@pytest.mark.negative
def test_internal_token_is_required(config, wallet_id: str) -> None:
    from tests.core.clients import WalletClient

    outsider = WalletClient(config.wallet_url, internal_token="guess")
    assert_error(outsider.get_wallet(wallet_id), 401, "UNAUTHORIZED")


@allure.story("Internal API")
def test_transactions_paginate_newest_first_and_filter(wallet_api, wallet_id: str) -> None:
    for n in range(3):
        assert_status(wallet_api.debit(wallet_id, 100, f"P{n}", f"TCP{n}"), 201)
    page = assert_status(wallet_api.transactions(wallet_id, page_size=2), 200)
    assert (page["total"], page["total_pages"]) == (4, 2)  # 3 debits + opening top-up
    assert [t["reference"] for t in page["items"]] == ["P2", "P1"]
    only = assert_status(wallet_api.transactions(wallet_id, booking_ref="TCP1"), 200)
    assert [t["reference"] for t in only["items"]] == ["P1"]
