"""App wiring shared by all services: logging, request ids, auth headers, health."""

import logging
import os
import time
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from contextvars import ContextVar

from fastapi import FastAPI, Header, Request

from common.bugs import active_bugs
from common.errors import APIError, install_error_handlers

REQUEST_ID_HEADER = "X-Request-ID"
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def configure_logging(service: str) -> None:
    handler = logging.StreamHandler()
    handler.addFilter(_RequestIdFilter())
    handler.setFormatter(
        logging.Formatter(f"%(asctime)s {service} %(levelname)s [%(request_id)s] %(message)s")
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(os.getenv("LOG_LEVEL", "INFO"))


def create_app(
    service: str, title: str, description: str, startup: Callable[[], None] | None = None
) -> FastAPI:
    configure_logging(service)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if startup is not None:
            startup()
        yield

    app = FastAPI(title=title, description=description, version="1.0.0", lifespan=lifespan)
    install_error_handlers(app)
    access_log = logging.getLogger("access")

    @app.middleware("http")
    async def _request_id(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex[:16]
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
            response.headers[REQUEST_ID_HEADER] = request_id
            if request.url.path != "/health":
                access_log.info(
                    "%s %s -> %s (%.0f ms)",
                    request.method,
                    request.url.path,
                    response.status_code,
                    (time.perf_counter() - started) * 1000,
                )
            return response
        finally:
            request_id_var.reset(token)

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, object]:
        return {"status": "ok", "service": service, "bug_mode": bool(active_bugs())}

    return app


def require_token(header_value: str | None, expected: str, name: str) -> None:
    if not header_value or header_value != expected:
        raise APIError(401, "UNAUTHORIZED", f"Missing or invalid {name}")


def internal_token_guard(expected_env: str = "INTERNAL_TOKEN"):
    """Dependency for service-to-service endpoints."""

    def _guard(x_internal_token: str | None = Header(default=None)) -> None:
        require_token(x_internal_token, os.getenv(expected_env, ""), "X-Internal-Token")

    return _guard


def outbound_headers() -> dict[str, str]:
    """Headers forwarded on service-to-service calls (request-id tracing)."""
    return {REQUEST_ID_HEADER: request_id_var.get()}
