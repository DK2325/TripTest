"""Prove each seeded bug is caught on its own.

For every bug: restart the services with BUG_MODE=true BUGS=<that bug>, run only the tests
marked catches(<that bug>), and record whether they failed (= bug caught). Finally restart
the clean build. Writes reports/bug_isolation.md. Takes a few minutes.

    python tools/bug_isolation.py            # all ten
    python tools/bug_isolation.py BUG-03     # just one
"""

import os
import subprocess
import sys
from pathlib import Path

ALL_BUGS = [f"BUG-{n:02d}" for n in range(1, 11)]
SERVICES = ["booking-service", "supplier-service", "wallet-service"]


def restart(bug: str | None) -> None:
    env = {**os.environ, "BUG_MODE": "true" if bug else "false", "BUGS": bug or ""}
    subprocess.run(
        ["docker", "compose", "up", "-d", "--wait", *SERVICES],
        env=env,
        check=True,
        capture_output=True,
    )


def run_tests(bug: str) -> tuple[bool, str]:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--bug",
            bug,
            "-n",
            "4",
            "-q",
            "--no-header",
            "-p",
            "no:cacheprovider",
        ],
        capture_output=True,
        text=True,
    )
    summary = (result.stdout.strip().splitlines() or ["no output"])[-1]
    return result.returncode == 1, summary  # exit code 1 = tests ran and some failed


def main() -> int:
    bugs = sys.argv[1:] or ALL_BUGS
    rows = []
    try:
        for bug in bugs:
            print(f"{bug}: restarting with only this bug on...", flush=True)
            restart(bug)
            caught, summary = run_tests(bug)
            print(f"{bug}: {'CAUGHT' if caught else 'ESCAPED'} ({summary})", flush=True)
            rows.append((bug, caught, summary))
    finally:
        print("restoring clean build...", flush=True)
        restart(None)
    caught_count = sum(caught for _, caught, _ in rows)
    lines = [
        "# Bug isolation run",
        "",
        f"Each bug switched on alone (`BUG_MODE=true BUGS=<id>`), then only its targeting "
        f"tests run. **Caught {caught_count}/{len(rows)}.**",
        "",
        "| Bug | Caught in isolation | pytest summary |",
        "|---|---|---|",
    ]
    lines += [f"| {bug} | {'yes' if c else '**NO**'} | {s} |" for bug, c, s in rows]
    Path("reports").mkdir(exist_ok=True)
    Path("reports/bug_isolation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if caught_count == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
