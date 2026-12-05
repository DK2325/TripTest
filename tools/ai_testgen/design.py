"""Turn acceptance criteria + an OpenAPI spec into a reviewed test-case table.

The model designs the cases; everything after that is deterministic code: the JSON is
validated against a strict schema, and the markdown, CSV and pytest skeletons are rendered
from the validated data. A malformed answer gets one repair round-trip, then a clear error.
"""

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from tools.ai_testgen.groq_client import Completion, GroqClient, GroqError

Priority = Literal["P1", "P2", "P3"]
CaseType = Literal["positive", "negative", "boundary", "security", "concurrency", "contract"]


class TestCase(BaseModel):
    __test__ = False  # not a pytest class

    id: str = Field(pattern=r"^TC-\d{2,3}$")
    title: str = Field(min_length=5, max_length=120)
    preconditions: str
    steps: list[str] = Field(min_length=1, max_length=10)
    expected: str
    priority: Priority
    type: CaseType
    covers: list[str] = Field(default_factory=list, description="AC / rule ids")


class TestDesign(BaseModel):
    __test__ = False

    feature: str
    cases: list[TestCase] = Field(min_length=5, max_length=40)


SYSTEM_PROMPT = """You are a senior SDET designing API test cases for a B2B travel booking system.
Read the acceptance criteria and the OpenAPI excerpt. Design test cases that a reviewer can
execute without guessing: concrete data, exact status codes and error codes from the
acceptance criteria. Cover every scenario and rule, boundary values on both sides of each
limit, negative and security cases (other agent's booking), and idempotent retries.
Do not invent endpoints or error codes that are not in the inputs.

Answer with a single JSON object, no prose:
{"feature": str,
 "cases": [{"id": "TC-01", "title": str, "preconditions": str, "steps": [str],
            "expected": str, "priority": "P1"|"P2"|"P3",
            "type": "positive"|"negative"|"boundary"|"security"|"concurrency"|"contract",
            "covers": ["AC-01", "R3"]}]}
P1 = money or data integrity at risk; P2 = core behaviour; P3 = cosmetic or rare.
Between 12 and 30 cases."""


def condense_openapi(spec: dict[str, Any], path_filter: str | None = None) -> str:
    """Endpoints with their parameters, bodies and responses; drops noise to save tokens."""
    lines = []
    for path, operations in spec.get("paths", {}).items():
        if path_filter and path_filter not in path:
            continue
        for method, op in operations.items():
            params = [p["name"] for p in op.get("parameters", [])]
            body = op.get("requestBody", {}).get("content", {}).get("application/json", {})
            body_ref = body.get("schema", {}).get("$ref", "").rsplit("/", 1)[-1]
            codes = ", ".join(op.get("responses", {}))
            lines.append(
                f"{method.upper()} {path}  params={params} body={body_ref or '-'} "
                f"responses=[{codes}]  {op.get('summary', '')}"
            )
    schemas = spec.get("components", {}).get("schemas", {})
    for name in ("TravelDateChange", "ModificationOut", "BookingCreate"):
        if name in schemas:
            fields = {k: v.get("type", v.get("$ref", "?")) for k, v in
                      schemas[name].get("properties", {}).items()}  # fmt: skip
            lines.append(f"schema {name}: {json.dumps(fields)}")
    return "\n".join(lines)


def extract_json(text: str) -> dict[str, Any]:
    """Tolerate a fenced block even in JSON mode; some models still wrap their answer."""
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    return json.loads(fenced.group(1) if fenced else text)


def design_tests(
    client: GroqClient, acceptance: str, api_excerpt: str
) -> tuple[TestDesign, list[Completion]]:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"## Acceptance criteria\n{acceptance}\n\n## OpenAPI excerpt\n{api_excerpt}",
        },
    ]
    completions = [client.chat(messages)]
    try:
        return TestDesign.model_validate(extract_json(completions[0].content)), completions
    except (json.JSONDecodeError, ValidationError) as first_error:
        messages += [
            {"role": "assistant", "content": completions[0].content},
            {
                "role": "user",
                "content": "That answer does not match the required JSON shape:\n"
                f"{str(first_error)[:1500]}\nReturn the corrected JSON object only.",
            },
        ]
        completions.append(client.chat(messages, temperature=0))
        try:
            return TestDesign.model_validate(extract_json(completions[1].content)), completions
        except (json.JSONDecodeError, ValidationError) as second_error:
            raise GroqError(
                f"Model output still invalid after one repair: {second_error}"
            ) from None
