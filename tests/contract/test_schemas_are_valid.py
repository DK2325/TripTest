"""Meta-test: every schema file is a valid Draft 2020-12 schema with a resolvable $id."""

import allure
import pytest
from jsonschema import Draft202012Validator

from tests.core.schema import SCHEMA_BASE, load_schema, schema_errors, schema_names
from tests.data.mock_data import load_mock

pytestmark = [pytest.mark.contract, allure.feature("Contracts")]


@pytest.mark.parametrize("name", schema_names())
def test_schema_is_valid(name: str) -> None:
    schema = load_schema(name)
    Draft202012Validator.check_schema(schema)
    assert schema["$id"] == f"{SCHEMA_BASE}{name}.json"
    assert schema.get("title"), "every contract needs a human-readable title"


@pytest.mark.unit
def test_provider_schema_is_strict_but_consumer_schema_is_tolerant() -> None:
    quote = load_mock("supplier_quote_ok")
    quote["loyalty_points"] = 120  # provider added a field
    assert schema_errors(quote, "supplier_quote"), "strict provider schema must flag new fields"
    assert not schema_errors(quote, "consumer_supplier_quote"), "consumer ignores extra fields"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        pytest.param(
            lambda q: q.pop("unit_price"), "'unit_price' is a required property", id="missing-field"
        ),
        pytest.param(
            lambda q: q.update(unit_price="13200"), "is not of type 'number'", id="retyped-field"
        ),
        pytest.param(
            lambda q: q["item"].update(depart_at="tomorrow"),
            "is not a 'date-time'",
            id="bad-timestamp",
        ),
    ],
)
def test_breaking_changes_violate_the_consumer_contract(mutate, message: str) -> None:
    quote = load_mock("supplier_quote_ok")
    mutate(quote)
    assert any(message in error for error in schema_errors(quote, "consumer_supplier_quote"))
