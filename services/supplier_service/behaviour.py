"""Failure-injection control plane for the mock supplier.

Rules are keyed by *target*: an inventory id (FL-..., HT-...), a route ("DEL-BOM"), a hotel
city ("GOI") or "*" for everything. Lookup goes most-specific first, so a test can break one
flight it created without affecting tests running in parallel on other workers.
"""

import threading
import time
from dataclasses import dataclass
from enum import StrEnum

from fastapi.responses import JSONResponse, Response

from common.errors import error_body

GLOBAL = "*"
PRICE_CHANGE_FACTOR = "1.12"  # price_changed quotes are 12% above the search price
MALFORMED_BODY = '{"item_id": "FL-TRUNCATED", "unit_price": 45'


class Mode(StrEnum):
    NORMAL = "normal"
    PRICE_CHANGED = "price_changed"
    SOLD_OUT = "sold_out"
    SLOW = "slow"
    ERROR_500 = "error_500"
    MALFORMED_JSON = "malformed_json"


@dataclass(frozen=True)
class Rule:
    mode: Mode
    delay_seconds: float = 5.0


NORMAL_RULE = Rule(Mode.NORMAL)


class BehaviourStore:
    def __init__(self) -> None:
        self._rules: dict[str, Rule] = {}
        self._lock = threading.Lock()

    def set(self, target: str, rule: Rule) -> None:
        with self._lock:
            if rule.mode == Mode.NORMAL:
                self._rules.pop(target, None)
            else:
                self._rules[target] = rule

    def clear(self, target: str | None = None) -> None:
        with self._lock:
            if target is None:
                self._rules.clear()
            else:
                self._rules.pop(target, None)

    def snapshot(self) -> dict[str, Rule]:
        with self._lock:
            return dict(self._rules)

    def resolve(self, *targets: str) -> Rule:
        with self._lock:
            for target in (*targets, GLOBAL):
                if target in self._rules:
                    return self._rules[target]
        return NORMAL_RULE


store = BehaviourStore()


def failure_response(rule: Rule) -> Response | None:
    """Apply transport-level failure modes. Returns a response to short-circuit with, or None."""
    if rule.mode == Mode.SLOW:
        time.sleep(rule.delay_seconds)
    elif rule.mode == Mode.ERROR_500:
        return JSONResponse(
            error_body("SUPPLIER_INTERNAL_ERROR", "Injected supplier failure"), status_code=500
        )
    elif rule.mode == Mode.MALFORMED_JSON:
        return Response(MALFORMED_BODY, status_code=200, media_type="application/json")
    return None
