"""JSON-schema validation for contract tests.

Schemas live in tests/contract/schemas. Each has an `$id` under SCHEMA_BASE, so a schema can
`$ref` another by file name (e.g. supplier_quote -> supplier_flight.json). All files are
loaded into one referencing Registry up front.
"""

import json
from functools import cache
from pathlib import Path
from typing import Any

import allure
from jsonschema import Draft202012Validator, FormatChecker, ValidationError
from referencing import Registry, Resource

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "contract" / "schemas"
SCHEMA_BASE = "https://schemas.triptest.example/"


@cache
def _registry() -> Registry:
    resources = []
    for path in SCHEMA_DIR.glob("*.json"):
        contents = json.loads(path.read_text(encoding="utf-8"))
        resources.append((contents["$id"], Resource.from_contents(contents)))
    return Registry().with_resources(resources)


@cache
def load_schema(name: str) -> dict[str, Any]:
    return json.loads((SCHEMA_DIR / f"{name}.json").read_text(encoding="utf-8"))


def schema_names() -> list[str]:
    return sorted(path.stem for path in SCHEMA_DIR.glob("*.json"))


def _leaves(error: ValidationError) -> list[ValidationError]:
    """oneOf/anyOf failures hide the real reason in .context; report the leaf errors."""
    if not error.context:
        return [error]
    return [leaf for sub in error.context for leaf in _leaves(sub)]


def schema_errors(instance: Any, name: str) -> list[str]:
    validator = Draft202012Validator(
        load_schema(name), registry=_registry(), format_checker=FormatChecker()
    )
    leaves = [leaf for error in validator.iter_errors(instance) for leaf in _leaves(error)]
    return [
        f"{'/'.join(map(str, error.absolute_path)) or '<root>'}: {error.message}"
        for error in sorted(leaves, key=lambda e: [str(p) for p in e.absolute_path])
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
