"""`make help`: list Makefile targets that have a `## description` (portable, no grep/awk)."""

import re
import sys
from pathlib import Path

TARGET = re.compile(r"^([A-Za-z0-9_-]+):[^=]*?##\s*(.+)$")


def targets(makefile: Path) -> list[tuple[str, str]]:
    lines = makefile.read_text(encoding="utf-8").splitlines()
    return [(m[1], m[2].strip()) for line in lines if (m := TARGET.match(line))]


def main(paths: list[str]) -> int:
    for path in paths or ["Makefile"]:
        for name, description in targets(Path(path)):
            print(f"{name:<16} {description}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
