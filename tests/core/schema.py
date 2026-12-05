"""JSON-schema validation for contract tests. Schemas live in tests/contract/schemas."""

import json
from functools import cache
from pathlib import Path
from typing import Any

import allure
from jsonschema import Draft202012Validator, FormatChecker

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "contract" / "schemas"


@cache
def load_schema(name: str) -> dict[str, Any]:
    return json.loads((SCHEMA_DIR / f"{name}.json").read_text(encoding="utf-8"))


def schema_errors(instance: Any, name: str) -> list[str]:
    validator = Draft202012Validator(load_schema(name), format_checker=FormatChecker())
    return [
        f"{'/'.join(map(str, error.absolute_path)) or '<root>'}: {error.message}"
        for error in sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path))
    ]


def assert_matches_schema(instance: Any, name: str) -> None:
    errors = schema_errors(instance, name)
    if errors:
        allure.attach(
            json.dumps(instance, indent=2, default=str),
            f"{name} payload",
            allure.attachment_type.JSON,
        )
    assert not errors, f"response violates schema '{name}':\n" + "\n".join(errors[:20])
