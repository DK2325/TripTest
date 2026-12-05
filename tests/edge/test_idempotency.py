"""Retries must never double-charge. Mobile networks and gateways retry POSTs; the
Idempotency-Key header turns a retry into a read of the original result."""

from concurrent.futures import ThreadPoolExecutor

import allure
import pytest

from tests.core.actors import Agent
from tests.core.assertions import assert_error, assert_money, assert_status
from tests.data.factories import flight_booking, idempotency_key

pytestmark = [
    pytest.mark.edge,
    pytest.mark.api,
    pytest.mark.regression,
    allure.feature("Idempotency"),
]


def debits(agent: Agent) -> list[dict]:
    items = assert_status(agent.client.transactions(), 200)["items"]
    return [t for t in items if t["type"] == "DEBIT"]


@allure.severity(allure.severity_level.BLOCKER)
@pytest.mark.catches("BUG-01")
def test_retry_with_same_key_returns_original_and_charges_once(agent: Agent, flight) -> None:
    key, body = idempotency_key(), flight_booking(flight)
    first = agent.client.create_booking(body, key=key)
    retry = agent.client.create_booking(body, key=key)

    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.headers.get("Idempotent-Replayed") == "true"
    assert retry.json()["id"] == first.json()["id"]
    assert len(debits(agent)) == 1
    assert_money(
        assert_status(agent.client.wallet(), 200)["balance"],
        agent.initial_balance - first.json()["total_amount"],
    )


@pytest.mark.catches("BUG-01")
def test_concurrent_retries_create_one_booking(agent: Agent, flight) -> None:
    key, body = idempotency_key(), flight_booking(flight)
    with ThreadPoolExecutor(max_workers=5) as pool:
        responses = list(pool.map(lambda _: agent.client.create_booking(body, key=key), range(5)))

    statuses = sorted(r.status_code for r in responses)
    assert statuses.count(201) == 1, statuses
    assert set(statuses) <= {200, 201, 409}, statuses  # 409 = original still in flight
    assert assert_status(agent.client.list_bookings(), 200)["total"] == 1
    assert len(debits(agent)) == 1


@pytest.mark.negative
@pytest.mark.catches("BUG-01")
def test_same_key_with_different_body_is_rejected(agent: Agent, flight) -> None:
    key = idempotency_key()
    assert_status(agent.client.create_booking(flight_booking(flight), key=key), 201)
    error = assert_error(
        agent.client.create_booking(flight_booking(flight, adults=2), key=key),
        422,
        "IDEMPOTENCY_KEY_REUSED",
    )
    assert "different request" in error["message"]
    assert len(debits(agent)) == 1


def test_keys_are_scoped_per_agent(agent_factory, flight) -> None:
    key = idempotency_key()
    first, second = agent_factory(), agent_factory()
    a = assert_status(first.client.create_booking(flight_booking(flight), key=key), 201)
    b = assert_status(second.client.create_booking(flight_booking(flight), key=key), 201)
    assert a["id"] != b["id"]


def test_failed_attempt_does_not_burn_the_key(agent_factory, flight_factory, wallet_api) -> None:
    agent = agent_factory(balance=1000)
    flight = flight_factory(price=4000)
    key, body = idempotency_key(), flight_booking(flight)
    assert_error(agent.client.create_booking(body, key=key), 402, "INSUFFICIENT_FUNDS")

    with allure.step("agent tops up and retries with the same key"):
        assert_status(wallet_api.topup(agent.id, 5000, "TOPUP-RETRY"), 201)
        assert_status(agent.client.create_booking(body, key=key), 201)
    assert len(debits(agent)) == 1
