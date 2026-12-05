"""Shared fixtures for every suite.

Isolation rule: tests never depend on each other or on mutable seed data. Each test that
books or pays gets its own agent (fresh wallet with a known balance) and, where inventory
matters, its own supplier flight/hotel on a unique route. That is what makes `-n auto` safe.
"""

import contextlib
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import allure
import pytest
import requests

from tests.core.actors import Agent, BookedTrip
from tests.core.assertions import assert_status
from tests.core.clients import BookingClient, SupplierClient, WalletClient
from tests.core.config import TestConfig, load_config
from tests.core.db import Database
from tests.data.factories import agent_payload, flight_booking, unique_city, unique_route

DEFAULT_BALANCE = 100_000.0


# --------------------------------------------------------------------------- hooks


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--bug",
        action="append",
        default=[],
        metavar="BUG-xx",
        help="only run tests marked catches(BUG-xx); repeatable",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Record `catches` bug ids as junit properties (read by tools/bug_hunt_report.py) and
    apply the --bug filter."""
    wanted = {bug.upper() for bug in config.getoption("--bug")}
    selected, deselected = [], []
    for item in items:
        bugs = {bug for mark in item.iter_markers("catches") for bug in mark.args}
        for bug_id in sorted(bugs):
            item.user_properties.append(("catches", bug_id))
        (selected if not wanted or bugs & wanted else deselected).append(item)
    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = selected


@pytest.fixture(autouse=True)
def _allure_bug_tags(request: pytest.FixtureRequest) -> None:
    for mark in request.node.iter_markers("catches"):
        for bug_id in mark.args:
            allure.dynamic.tag(bug_id)


def pytest_sessionfinish(session: pytest.Session) -> None:
    """Write Allure environment info once (controller process only, not xdist workers)."""
    alluredir = session.config.getoption("--alluredir", default=None)
    if not alluredir or hasattr(session.config, "workerinput"):
        return
    cfg = load_config()
    bug_mode = "unknown"
    with contextlib.suppress(requests.RequestException, KeyError, ValueError):
        bug_mode = str(requests.get(f"{cfg.booking_url}/health", timeout=3).json()["bug_mode"])
    lines = [f"TEST_ENV={cfg.env}", f"BOOKING_URL={cfg.booking_url}", f"BUG_MODE={bug_mode}"]
    Path(alluredir).mkdir(parents=True, exist_ok=True)
    Path(alluredir, "environment.properties").write_text("\n".join(lines) + "\n")


# --------------------------------------------------------------------------- infrastructure


@pytest.fixture(scope="session")
def config() -> TestConfig:
    return load_config()


def _require_up(client: Any, name: str) -> None:
    try:
        healthy = client.health().status_code == 200
    except requests.RequestException:
        healthy = False
    if not healthy:
        pytest.exit(
            f"{name} is not reachable at {client.base_url}. Start the stack with `make up`.",
            returncode=3,
        )


@pytest.fixture(scope="session")
def booking_api(config: TestConfig) -> BookingClient:
    client = BookingClient(config.booking_url, config.request_timeout, config.admin_token)
    _require_up(client, "booking-service")
    return client


@pytest.fixture(scope="session")
def supplier_api(config: TestConfig) -> SupplierClient:
    client = SupplierClient(config.supplier_url, config.supplier_api_key, config.request_timeout)
    _require_up(client, "supplier-service")
    return client


@pytest.fixture(scope="session")
def wallet_api(config: TestConfig) -> WalletClient:
    client = WalletClient(config.wallet_url, config.internal_token, config.request_timeout)
    _require_up(client, "wallet-service")
    return client


@pytest.fixture(scope="session")
def db(config: TestConfig) -> Database:
    database = Database(config)
    try:
        database.ping()
    except Exception as exc:  # noqa: BLE001 - any failure means "MySQL not reachable"
        pytest.exit(
            f"MySQL not reachable at {config.db_host}:{config.db_port}: {exc}", returncode=3
        )
    return database


# --------------------------------------------------------------------------- agents


@pytest.fixture
def agent_factory(booking_api: BookingClient) -> Callable[..., Agent]:
    """Create an isolated agent with a wallet holding exactly `balance` INR."""

    def make(balance: float = DEFAULT_BALANCE) -> Agent:
        payload = agent_payload(balance)
        with allure.step(f"create test agent with balance {balance}"):
            created = assert_status(booking_api.create_agent(payload), 201)
            login = assert_status(booking_api.login(payload["email"], payload["password"]), 200)
        token = login["access_token"]
        return Agent(
            id=created["id"],
            email=payload["email"],
            password=payload["password"],
            name=payload["name"],
            initial_balance=balance,
            token=token,
            client=booking_api.as_agent(token),
        )

    return make


@pytest.fixture
def agent(agent_factory: Callable[..., Agent]) -> Agent:
    """A fresh agent with DEFAULT_BALANCE in the wallet."""
    return agent_factory()


@pytest.fixture(scope="session")
def demo_agent_client(booking_api: BookingClient, config: TestConfig) -> BookingClient:
    """Seeded demo agent, for read-only tests (search) that need no isolation."""
    login = assert_status(booking_api.login(config.demo_email, config.demo_password), 200)
    return booking_api.as_agent(login["access_token"])


# --------------------------------------------------------------------------- inventory


def utc_now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


@pytest.fixture
def flight_factory(supplier_api: SupplierClient) -> Callable[..., dict[str, Any]]:
    """Create a dedicated supplier flight. Defaults: unique route, 10 days out, 20 seats."""

    def make(
        hours_ahead: float = 240,
        seats: int = 20,
        price: float = 5000.0,
        route: tuple[str, str] | None = None,
        depart_at: datetime | None = None,
        **fields: Any,
    ) -> dict[str, Any]:
        origin, destination = route or unique_route()
        departure = depart_at or utc_now() + timedelta(hours=hours_ahead)
        response = supplier_api.create_flight(
            departure, origin=origin, destination=destination, seats=seats, price=price, **fields
        )
        return assert_status(response, 201)

    return make


@pytest.fixture
def flight(flight_factory: Callable[..., dict[str, Any]]) -> dict[str, Any]:
    return flight_factory()


FRESH_CITY_ATTEMPTS = 25


@pytest.fixture
def fresh_city(supplier_api: SupplierClient) -> Callable[[], str]:
    """A random city code that has no hotels yet.

    Hotel search filters by city alone, and the database keeps every hotel earlier runs
    created, so a random 3-letter code (17,576 of them) is not enough: after a few hundred
    test cities a new one starts colliding with old hotels. Checking the supplier first keeps
    city-based assertions exact on a dirty database.
    """

    def pick() -> str:
        for _ in range(FRESH_CITY_ATTEMPTS):
            city = unique_city()
            if not assert_status(supplier_api.search_hotels(city), 200)["hotels"]:
                return city
        pytest.fail(f"no hotel-free city code in {FRESH_CITY_ATTEMPTS} tries; run `make clean`")

    return pick


@pytest.fixture
def hotel_factory(
    supplier_api: SupplierClient, fresh_city: Callable[[], str]
) -> Callable[..., dict[str, Any]]:
    def make(
        rooms: int = 10, price_per_night: float = 4000.0, city: str | None = None, **fields: Any
    ) -> dict[str, Any]:
        response = supplier_api.create_hotel(
            city=city or fresh_city(), rooms=rooms, price_per_night=price_per_night, **fields
        )
        return assert_status(response, 201)

    return make


@pytest.fixture
def booked_flight(agent: Agent, flight: dict[str, Any]) -> BookedTrip:
    """A confirmed one-adult booking on a dedicated flight 10 days out."""
    with allure.step("precondition: confirmed flight booking"):
        booking = assert_status(agent.client.create_booking(flight_booking(flight)), 201)
    return BookedTrip(agent, flight, booking)


@pytest.fixture
def supplier_behaviour(supplier_api: SupplierClient) -> Iterator[Callable[..., None]]:
    """Set a supplier failure mode for a target; every target is reset after the test."""
    targets: list[str] = []

    def apply(mode: str, target: str, delay_seconds: float | None = None) -> None:
        with allure.step(f"supplier behaviour {mode} on {target}"):
            assert_status(supplier_api.set_behaviour(mode, target, delay_seconds), 200)
        targets.append(target)

    yield apply
    for target in targets:
        supplier_api.clear_behaviour(target)
