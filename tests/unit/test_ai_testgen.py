"""tools/ai_testgen without the network: Groq is replaced by an httpx MockTransport."""

import csv
import io
import json
from collections.abc import Callable

import allure
import httpx
import pytest

from tools.ai_testgen.design import TestDesign, condense_openapi, design_tests, extract_json
from tools.ai_testgen.groq_client import (
    GroqClient,
    GroqError,
    MissingApiKey,
    Settings,
    retry_delay,
)
from tools.ai_testgen.render import CSV_COLUMNS, function_name, to_csv, to_markdown, to_pytest

pytestmark = [pytest.mark.unit, allure.feature("AI test design tool (unit)")]


def case(n: int, **overrides) -> dict:
    data = {
        "id": f"TC-{n:02d}",
        "title": f"Case number {n} with a | pipe",
        "preconditions": "a confirmed booking",
        "steps": ["send PATCH", 'check """quotes""" and \\backslash'],
        "expected": "200 and wallet_action CHARGED",
        "priority": "P1",
        "type": "boundary",
        "covers": ["AC-01"],
    }
    data.update(overrides)
    return data


DESIGN = {"feature": "Change travel date", "cases": [case(n) for n in range(1, 6)]}


def completion(content: str) -> dict:
    return {
        "model": "test-model",
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50},
    }


def client_with(handler: Callable[[httpx.Request], httpx.Response]) -> GroqClient:
    settings = Settings(api_key="gsk_test", model="test-model", base_url="https://groq.test/v1")
    return GroqClient(settings, httpx.Client(transport=httpx.MockTransport(handler)))


@pytest.fixture(autouse=True)
def _no_sleep(mocker) -> None:
    mocker.patch("tools.ai_testgen.groq_client.time.sleep")


# ----------------------------------------------------------------------------- client


def test_missing_key_explains_what_to_do(monkeypatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(MissingApiKey, match="console.groq.com"):
        Settings.from_env("default-model")


def test_model_defaults_and_override(monkeypatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x")
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    assert Settings.from_env("default-model").model == "default-model"
    monkeypatch.setenv("GROQ_MODEL", "other-model")
    assert Settings.from_env("default-model").model == "other-model"


def test_rate_limit_is_retried_then_succeeds() -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) < 3:
            return httpx.Response(429, headers={"retry-after": "1"}, json={"error": "slow down"})
        return httpx.Response(200, json=completion('{"ok": true}'))

    result = client_with(handler).chat([{"role": "user", "content": "hi"}])
    assert result.content == '{"ok": true}'
    assert len(calls) == 3
    sent = json.loads(calls[0].content)
    assert sent["model"] == "test-model"
    assert sent["response_format"] == {"type": "json_object"}
    assert calls[0].headers["authorization"] == "Bearer gsk_test"


def test_gives_up_after_max_attempts() -> None:
    client = client_with(lambda r: httpx.Response(503))
    with pytest.raises(GroqError, match="after 5 attempts"):
        client.chat([{"role": "user", "content": "hi"}])


@pytest.mark.parametrize(("status", "message"), [(401, "API key"), (404, "GROQ_MODEL")])
def test_non_retryable_errors_are_explained(status: int, message: str) -> None:
    client = client_with(lambda r: httpx.Response(status, json={"error": {}}))
    with pytest.raises(GroqError, match=message):
        client.chat([{"role": "user", "content": "hi"}])


@pytest.mark.parametrize(
    ("headers", "attempt", "expected"),
    [
        ({"retry-after": "7"}, 1, 7.0),
        ({"retry-after": "999"}, 1, 60.0),
        ({}, 3, 8.0),
        ({}, 9, 30.0),
    ],
)
def test_retry_delay(headers: dict, attempt: int, expected: float) -> None:
    assert retry_delay(httpx.Response(429, headers=headers), attempt) == expected


# ----------------------------------------------------------------------------- design


def test_invalid_answer_gets_one_repair_round() -> None:
    answers = iter(['{"feature": "x", "cases": []}', json.dumps(DESIGN)])
    client = client_with(lambda r: httpx.Response(200, json=completion(next(answers))))
    design, completions = design_tests(client, "AC text", "PATCH /bookings")
    assert len(design.cases) == 5
    assert len(completions) == 2


def test_still_invalid_after_repair_is_an_error() -> None:
    client = client_with(lambda r: httpx.Response(200, json=completion("not json")))
    with pytest.raises(GroqError, match="after one repair"):
        design_tests(client, "AC text", "PATCH /bookings")


def test_fenced_json_is_accepted() -> None:
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_openapi_is_condensed_and_filtered() -> None:
    spec = {
        "paths": {
            "/bookings/{booking_id}/travel-date": {
                "patch": {
                    "summary": "Change Travel Date",
                    "parameters": [{"name": "booking_id"}],
                    "requestBody": {"content": {"application/json": {
                        "schema": {"$ref": "#/components/schemas/TravelDateChange"}}}},
                    "responses": {"200": {}, "422": {}},
                }
            },
            "/health": {"get": {"responses": {"200": {}}}},
        }
    }  # fmt: skip
    text = condense_openapi(spec, "/bookings")
    assert "PATCH /bookings/{booking_id}/travel-date" in text
    assert "body=TravelDateChange" in text
    assert "/health" not in text


# ----------------------------------------------------------------------------- render


def test_csv_has_the_required_columns() -> None:
    rows = list(csv.reader(io.StringIO(to_csv(TestDesign.model_validate(DESIGN)))))
    assert rows[0] == CSV_COLUMNS
    assert len(rows) == 6
    assert rows[1][3].startswith("1. send PATCH")


def test_markdown_escapes_pipes_and_counts() -> None:
    text = to_markdown(TestDesign.model_validate(DESIGN), "docs/x.md", "test-model")
    assert "\\|" in text
    assert "**5 cases.**" in text


def test_pytest_drafts_compile_even_with_hostile_text() -> None:
    source = to_pytest(TestDesign.model_validate(DESIGN), "docs/x.md")
    compile(source, "draft.py", "exec")
    assert source.count("pytest.skip(") == 5
    assert "@pytest.mark.edge" in source


def test_function_names_are_valid_identifiers() -> None:
    names = [function_name(c) for c in TestDesign.model_validate(DESIGN).cases]
    assert all(name.isidentifier() for name in names)
    assert len(set(names)) == len(names)
