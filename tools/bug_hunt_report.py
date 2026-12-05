"""Turn a junit XML from a BUG_MODE=true run into a "which seeded bugs did we catch" report.

Tests declare the bug they target with @pytest.mark.catches("BUG-xx"); conftest copies that
into junit <property name="catches">. A bug counts as caught when at least one of its tests
failed. Usage:

    python tools/bug_hunt_report.py reports/bughunt-junit.xml [--out reports/bug_hunt.md]

Exit code 1 if any seeded bug escaped (so the CI bug-hunt job proves the suite's strength).
"""

import argparse
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ALL_BUGS = [f"BUG-{n:02d}" for n in range(1, 11)]


def collect(junit_path: Path) -> dict[str, list[tuple[str, str]]]:
    """bug id -> [(test id, outcome)]"""
    by_bug: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for case in ET.parse(junit_path).getroot().iter("testcase"):
        bugs = [p.get("value", "") for p in case.iter("property") if p.get("name") == "catches"]
        if not bugs:
            continue
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "failed"
        elif case.find("skipped") is not None:
            outcome = "skipped"
        else:
            outcome = "passed"
        test_id = f"{case.get('classname')}::{case.get('name')}"
        for bug in bugs:
            by_bug[bug].append((test_id, outcome))
    return by_bug


def render(by_bug: dict[str, list[tuple[str, str]]]) -> tuple[str, int]:
    caught = [bug for bug in ALL_BUGS if any(o == "failed" for _, o in by_bug.get(bug, []))]
    lines = [
        "# Bug hunt report",
        "",
        f"**Seeded bugs caught: {len(caught)}/{len(ALL_BUGS)}**",
        "",
        "| Bug | Caught | Failing tests | Targeting tests |",
        "|---|---|---|---|",
    ]
    for bug in ALL_BUGS:
        tests = by_bug.get(bug, [])
        failing = [t for t, o in tests if o == "failed"]
        mark = "yes" if failing else "**NO**"
        lines.append(f"| {bug} | {mark} | {len(failing)} | {len(tests)} |")
    lines += ["", "## Failing tests per bug", ""]
    for bug in ALL_BUGS:
        failing = [t for t, o in by_bug.get(bug, []) if o == "failed"]
        lines.append(f"- **{bug}**: " + (", ".join(f"`{t}`" for t in failing) or "none"))
    return "\n".join(lines) + "\n", len(caught)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("junit", type=Path)
    parser.add_argument("--out", type=Path, default=Path("reports/bug_hunt.md"))
    args = parser.parse_args()
    report, caught = render(collect(args.junit))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    print(report)
    return 0 if caught == len(ALL_BUGS) else 1


if __name__ == "__main__":
    sys.exit(main())
