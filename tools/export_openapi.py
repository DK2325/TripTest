"""Export the OpenAPI spec of each running service to docs/openapi/<service>.json.

    python tools/export_openapi.py            # services from tests/config/local.env

FastAPI generates the specs from the code, so this is the source of truth for the AI test
design tool and for reviewers who do not want to start the stack.
"""

import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.core.config import load_config  # noqa: E402

OUT = ROOT / "docs" / "openapi"


def main() -> int:
    config = load_config()
    services = {
        "booking-service": config.booking_url,
        "wallet-service": config.wallet_url,
        "supplier-service": config.supplier_url,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    for name, url in services.items():
        try:
            spec = httpx.get(f"{url}/openapi.json", timeout=10).raise_for_status().json()
        except httpx.HTTPError as exc:
            print(f"{name}: not reachable at {url} ({exc}). Run `make up` first.", file=sys.stderr)
            return 1
        path = OUT / f"{name}.json"
        path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"{name}: {len(spec.get('paths', {}))} paths -> {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
