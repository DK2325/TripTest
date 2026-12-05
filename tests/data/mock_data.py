"""Loader for the canned JSON payloads in tests/data/mock_json."""

import copy
import json
from functools import cache
from pathlib import Path
from typing import Any

MOCK_DIR = Path(__file__).resolve().parent / "mock_json"


@cache
def _read(name: str) -> Any:
    return json.loads((MOCK_DIR / f"{name}.json").read_text(encoding="utf-8"))


def load_mock(name: str) -> Any:
    """Return a deep copy so a test can mutate its payload without affecting others."""
    return copy.deepcopy(_read(name))
