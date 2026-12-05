"""Render a validated TestDesign as markdown, CSV and pytest skeleton drafts."""

import csv
import io
import re

from tools.ai_testgen.design import TestCase, TestDesign

CSV_COLUMNS = ["ID", "Title", "Preconditions", "Steps", "Expected", "Priority", "Type", "Covers"]


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def to_markdown(design: TestDesign, source: str, model: str) -> str:
    lines = [
        f"# Test cases: {design.feature}",
        "",
        f"Generated from `{source}` by `tools/ai_testgen` with `{model}`. **Draft: review before "
        "use.** Every case must be checked against the acceptance criteria by a person.",
        "",
        "| ID | Title | Preconditions | Steps | Expected | Priority | Type | Covers |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for case in design.cases:
        steps = "<br>".join(f"{i}. {_cell(step)}" for i, step in enumerate(case.steps, 1))
        lines.append(
            f"| {case.id} | {_cell(case.title)} | {_cell(case.preconditions)} | {steps} | "
            f"{_cell(case.expected)} | {case.priority} | {case.type} | {', '.join(case.covers)} |"
        )
    by_priority = {p: sum(c.priority == p for c in design.cases) for p in ("P1", "P2", "P3")}
    by_type: dict[str, int] = {}
    for case in design.cases:
        by_type[case.type] = by_type.get(case.type, 0) + 1
    lines += [
        "",
        f"**{len(design.cases)} cases.** Priority: "
        + ", ".join(f"{p} {n}" for p, n in by_priority.items())
        + ". Type: "
        + ", ".join(f"{t} {n}" for t, n in sorted(by_type.items()))
        + ".",
    ]
    return "\n".join(lines) + "\n"


def to_csv(design: TestDesign) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for case in design.cases:
        writer.writerow(
            [
                case.id,
                case.title,
                case.preconditions,
                "\n".join(f"{i}. {step}" for i, step in enumerate(case.steps, 1)),
                case.expected,
                case.priority,
                case.type,
                ", ".join(case.covers),
            ]
        )
    return buffer.getvalue()


def function_name(case: TestCase) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", case.title.lower()).strip("_")
    return f"test_{case.id.lower().replace('-', '_')}_{slug}"[:80].rstrip("_")


MARKERS = {
    "negative": ["api", "negative"],
    "boundary": ["api", "edge"],
    "security": ["api", "negative"],
    "concurrency": ["api", "edge"],
    "contract": ["contract"],
    "positive": ["api"],
}


def _safe(text: str) -> str:
    """Model text must not be able to close the docstring or start an escape sequence."""
    return text.replace('"""', "'''").replace("\\", "/")


def _docstring(case: TestCase) -> list[str]:
    return [
        f'    """{case.id} [{case.priority}] {_safe(case.title)}',
        "",
        f"    Covers: {', '.join(case.covers) or '-'}",
        f"    Preconditions: {_safe(case.preconditions)}",
        "    Steps:",
        *[f"      {i}. {_safe(step)}" for i, step in enumerate(case.steps, 1)],
        f"    Expected: {_safe(case.expected)}",
        '    """',
    ]


def to_pytest(design: TestDesign, source: str) -> str:
    lines = [
        f'"""DRAFT pytest skeletons for: {design.feature}.',
        "",
        f"Generated from {source} by tools/ai_testgen.",
        "Not collected by the suite (drafts/ is outside testpaths). To adopt a case: move it to",
        "tests/api/, replace the skip with real steps using the fixtures in tests/conftest.py,",
        "and delete this header.",
        '"""',
        "",
        "import pytest",
        "",
    ]
    for case in design.cases:
        lines += ["", *[f"@pytest.mark.{m}" for m in MARKERS[case.type]]]
        lines.append(f"def {function_name(case)}(agent, flight_factory) -> None:")
        lines += _docstring(case)
        lines += ['    pytest.skip("draft: not implemented")', ""]
    return "\n".join(lines).rstrip() + "\n"
