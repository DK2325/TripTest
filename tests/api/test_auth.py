from datetime import UTC, datetime, timedelta

import allure
import jwt
import pytest

from tests.core.actors import Agent
from tests.core.assertions import assert_error, assert_status
from tests.data.factories import agent_payload

pytestmark = [pytest.mark.api, pytest.mark.regression, allure.feature("Authentication")]


@allure.story("Login")
def test_login_returns_bearer_token_and_profile(booking_api, agent: Agent) -> None:
    body = assert_status(booking_api.login(agent.email, agent.password), 200)
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert body["agent"] == {
        "id": agent.id,
        "email": agent.email,
        "name": agent.name,
        "agency_name": body["agent"]["agency_name"],
    }


@allure.story("Login")
def test_login_email_is_case_insensitive(booking_api, agent: Agent) -> None:
    assert_status(booking_api.login(agent.email.upper(), agent.password), 200)


@allure.story("Login")
@pytest.mark.negative
@pytest.mark.parametrize(
    ("email", "password"),
    [
        pytest.param("{email}", "Wrong-password-1", id="wrong-password"),
        pytest.param("nobody.{suffix}@agents.example.com", "{password}", id="unknown-email"),
        pytest.param("{email}", "", id="empty-password-is-422"),
    ],
)
def test_login_rejects_bad_credentials(
    booking_api, agent: Agent, email: str, password: str
) -> None:
    email = email.format(email=agent.email, suffix=agent.id.lower())
    password = password.format(password=agent.password)
    response = booking_api.login(email, password)
    if password == "":
        assert_error(response, 422, "VALIDATION_ERROR")
    else:
        error = assert_error(response, 401, "INVALID_CREDENTIALS")
        assert "incorrect" in error["message"]  # same message for both: no user enumeration


@allure.story("Login")
@pytest.mark.negative
@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"password": "x"}, id="missing-email"),
        pytest.param({"email": "riya@skyways.example.com"}, id="missing-password"),
        pytest.param({"email": "not-an-email", "password": "x"}, id="malformed-email"),
        pytest.param({}, id="empty-body"),
    ],
)
def test_login_validates_payload(booking_api, payload: dict) -> None:
    assert_error(booking_api.post("/auth/login", json=payload), 422, "VALIDATION_ERROR")


@allure.story("Session")
def test_me_returns_the_logged_in_agent(agent: Agent) -> None:
    assert assert_status(agent.client.me(), 200)["id"] == agent.id


@allure.story("Session")
@pytest.mark.negative
@pytest.mark.parametrize(
    "authorization",
    [
        pytest.param(None, id="no-header"),
        pytest.param("Bearer not-a-jwt", id="garbage-token"),
        pytest.param("Basic dXNlcjpwYXNz", id="wrong-scheme"),
    ],
)
def test_protected_routes_require_a_valid_token(booking_api, authorization: str | None) -> None:
    headers = {"Authorization": authorization} if authorization else {}
    assert_error(booking_api.get("/auth/me", headers=headers), 401, "UNAUTHORIZED")


@allure.story("Session")
@pytest.mark.negative
def test_token_signed_with_another_secret_is_rejected(booking_api, agent: Agent) -> None:
    forged = jwt.encode(
        {"sub": agent.id, "exp": datetime.now(UTC) + timedelta(hours=1)}, "attacker-secret"
    )
    response = booking_api.get("/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert_error(response, 401, "UNAUTHORIZED")


@allure.story("Agent onboarding (test hook)")
def test_admin_creates_agent_with_wallet(booking_api, wallet_api) -> None:
    payload = agent_payload(balance=12345.5)
    created = assert_status(booking_api.create_agent(payload), 201)
    assert created["balance"] == 12345.5
    wallet = assert_status(wallet_api.get_wallet(created["id"]), 200)
    assert wallet["balance"] == 12345.5


@allure.story("Agent onboarding (test hook)")
@pytest.mark.negative
def test_admin_endpoint_requires_admin_token(booking_api) -> None:
    response = booking_api.create_agent(agent_payload(), admin_token="wrong")
    assert_error(response, 401, "UNAUTHORIZED")


@allure.story("Agent onboarding (test hook)")
@pytest.mark.negative
def test_duplicate_agent_email_is_rejected(booking_api, agent: Agent) -> None:
    response = booking_api.create_agent(agent_payload(email=agent.email))
    assert_error(response, 409, "AGENT_EXISTS")


@allure.story("Agent onboarding (test hook)")
@pytest.mark.negative
@pytest.mark.parametrize(
    "override",
    [
        pytest.param({"password": "short"}, id="password-too-short"),
        pytest.param({"initial_balance": -1}, id="negative-balance"),
        pytest.param({"name": ""}, id="empty-name"),
        pytest.param({"email": "bad"}, id="bad-email"),
    ],
)
def test_admin_create_agent_validation(booking_api, override: dict) -> None:
    assert_error(booking_api.create_agent(agent_payload(**override)), 422, "VALIDATION_ERROR")
