"""CLI: acceptance criteria + OpenAPI spec -> test-case table (md + csv) + pytest drafts.

    python -m tools.ai_testgen docs/acceptance/booking_modification.md \\
        --spec docs/openapi/booking-service.json --path-filter /bookings

    python -m tools.ai_testgen --list-models

Reads GROQ_API_KEY (and optional GROQ_MODEL, GROQ_BASE_URL) from the environment or from .env
at the repository root. Output goes to tools/ai_testgen/drafts/<feature>/ (git-ignored);
--out writes elsewhere, e.g. the committed sample.
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from tools.ai_testgen.design import TestDesign, condense_openapi, design_tests
from tools.ai_testgen.groq_client import GroqClient, GroqError, Settings
from tools.ai_testgen.render import to_csv, to_markdown, to_pytest

ROOT = Path(__file__).resolve().parents[2]
DRAFTS = Path(__file__).resolve().parent / "drafts"
DEFAULT_MODEL = "openai/gpt-oss-120b"  # Llama chat models are not on the free plan (D30)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m tools.ai_testgen", description=__doc__)
    parser.add_argument("acceptance", nargs="?", type=Path, help="acceptance-criteria markdown")
    parser.add_argument("--spec", type=Path, help="OpenAPI JSON of the service under test")
    parser.add_argument("--path-filter", help="only endpoints whose path contains this")
    parser.add_argument("--out", type=Path, help="output folder (default drafts/<feature>)")
    parser.add_argument("--list-models", action="store_true", help="list models on your key")
    return parser.parse_args(argv)


def write_outputs(
    out: Path, design: TestDesign, source: str, model: str, usage: dict[str, int]
) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    stem = out.name.replace("-", "_")
    generation = {"source": source, "model": model, **usage}
    files = {
        out / "test_cases.md": to_markdown(design, source, model),
        out / "test_cases.csv": to_csv(design),
        out / f"test_{stem}_draft.py": to_pytest(design, source),
        out / "generation.json": json.dumps(generation, indent=2) + "\n",
        out / "design.json": design.model_dump_json(indent=2) + "\n",
    }
    for path, content in files.items():
        path.write_text(content, encoding="utf-8", newline="\n")
    return list(files)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = parse_args(sys.argv[1:] if argv is None else argv)
    load_dotenv(ROOT / ".env", override=False)
    try:
        client = GroqClient(Settings.from_env(DEFAULT_MODEL))
        if args.list_models:
            print("\n".join(client.list_models()))
            return 0
        if not args.acceptance or not args.spec:
            print("acceptance file and --spec are required (see --help)", file=sys.stderr)
            return 2
        acceptance = args.acceptance.read_text(encoding="utf-8")
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        design, completions = design_tests(
            client, acceptance, condense_openapi(spec, args.path_filter)
        )
    except GroqError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    source = args.acceptance.as_posix()
    usage = {
        "calls": len(completions),
        "prompt_tokens": sum(c.prompt_tokens for c in completions),
        "completion_tokens": sum(c.completion_tokens for c in completions),
        "cases": len(design.cases),
    }
    out = args.out or DRAFTS / args.acceptance.stem.replace("_", "-")
    for path in write_outputs(out, design, source, completions[-1].model, usage):
        print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
