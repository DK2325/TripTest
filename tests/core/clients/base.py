"""Base HTTP client: one requests.Session, request logging and Allure attachments.

Clients return the raw `requests.Response`. Tests assert on status codes and bodies
themselves, so a negative test never has to fight a client that raises.
"""

import json
import time
from typing import Any

import allure
import requests

from tests.core.logger import get_logger

log = get_logger("http")

MOCK_NOW_HEADER = "X-Mock-Now"


def _pretty(body: Any) -> str:
    try:
        return json.dumps(body, indent=2, default=str)
    except (TypeError, ValueError):
        return str(body)


class BaseClient:
    service = "service"

    def __init__(
        self, base_url: str, headers: dict[str, str] | None = None, timeout: float = 15
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json", **(headers or {})})

    def request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        kwargs.setdefault("timeout", self.timeout)
        url = f"{self.base_url}{path}"
        with allure.step(f"{self.service}: {method} {path}"):
            started = time.perf_counter()
            response = self.session.request(method, url, **kwargs)
            elapsed_ms = (time.perf_counter() - started) * 1000
            log.info("%s %s -> %s (%.0f ms)", method, path, response.status_code, elapsed_ms)
            self._attach(method, url, kwargs, response)
        return response

    @staticmethod
    def _attach(method: str, url: str, kwargs: dict[str, Any], response: requests.Response) -> None:
        request_text = f"{method} {url}"
        if kwargs.get("params"):
            request_text += f"\nparams: {_pretty(kwargs['params'])}"
        if kwargs.get("json") is not None:
            request_text += f"\n\n{_pretty(kwargs['json'])}"
        allure.attach(request_text, "request", allure.attachment_type.TEXT)
        allure.attach(
            f"HTTP {response.status_code}\n\n{response.text[:5000]}",
            "response",
            allure.attachment_type.TEXT,
        )

    def get(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("POST", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("DELETE", path, **kwargs)
