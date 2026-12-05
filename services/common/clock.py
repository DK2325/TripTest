"""Time source with a per-request override for tests.

When TEST_HOOKS=true a request may carry `X-Mock-Now: 2026-12-10T08:00:00Z`. The override is
scoped to that single request, so parallel tests can "time travel" independently without a
shared global clock.
"""

import os
from datetime import UTC, datetime

from fastapi import Request

from common.errors import APIError

MOCK_NOW_HEADER = "X-Mock-Now"


def test_hooks_enabled() -> bool:
    return os.getenv("TEST_HOOKS", "false").strip().lower() == "true"


def utcnow() -> datetime:
    return datetime.now(UTC)


def parse_instant(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def request_now(request: Request) -> datetime:
    """FastAPI dependency: the current instant, honouring X-Mock-Now when hooks are on."""
    override = request.headers.get(MOCK_NOW_HEADER)
    if override and test_hooks_enabled():
        try:
            return parse_instant(override).astimezone(UTC)
        except ValueError as exc:
            raise APIError(400, "INVALID_MOCK_NOW", f"Bad {MOCK_NOW_HEADER} value") from exc
    return utcnow()


def as_utc(value: datetime) -> datetime:
    """MySQL DATETIME columns are naive UTC; make them timezone-aware."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def to_db(value: datetime) -> datetime:
    """Store as naive UTC."""
    return value.astimezone(UTC).replace(tzinfo=None)
