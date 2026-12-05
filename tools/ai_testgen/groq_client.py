"""Minimal client for Groq's OpenAI-compatible chat completions endpoint.

Plain HTTP (httpx) rather than an SDK: one endpoint is used, and the retry policy for the
free tier's rate limits is explicit here instead of hidden in a library default.
"""

import logging
import os
import time
from dataclasses import dataclass
from typing import Any

import httpx

log = logging.getLogger("ai_testgen")

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
RETRYABLE = {429, 500, 502, 503, 504}


class GroqError(RuntimeError):
    pass


class MissingApiKey(GroqError):
    def __init__(self) -> None:
        super().__init__(
            "GROQ_API_KEY is not set.\n"
            "  1. Create a free key at https://console.groq.com/keys\n"
            "  2. Put it in .env at the repository root:  GROQ_API_KEY=gsk_...\n"
            "     (.env is git-ignored; .env.example lists every variable)\n"
            "  or export it in your shell for this session."
        )


@dataclass(frozen=True)
class Settings:
    api_key: str
    model: str
    base_url: str = DEFAULT_BASE_URL
    timeout: float = 60.0
    max_attempts: int = 5

    @classmethod
    def from_env(cls, default_model: str) -> "Settings":
        key = os.environ.get("GROQ_API_KEY", "").strip()
        if not key:
            raise MissingApiKey()
        return cls(
            api_key=key,
            model=os.environ.get("GROQ_MODEL", "").strip() or default_model,
            base_url=os.environ.get("GROQ_BASE_URL", DEFAULT_BASE_URL).rstrip("/"),
        )


@dataclass(frozen=True)
class Completion:
    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int


def retry_delay(response: httpx.Response | None, attempt: int) -> float:
    """Honour Retry-After when the server sends it; otherwise back off exponentially."""
    if response is not None:
        header = response.headers.get("retry-after")
        if header:
            try:
                return min(float(header), 60.0)
            except ValueError:
                pass
    return min(2.0**attempt, 30.0)


class GroqClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None) -> None:
        self.settings = settings
        self.http = http or httpx.Client(timeout=settings.timeout)

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.2) -> Completion:
        body: dict[str, Any] = {
            "model": self.settings.model,
            "messages": messages,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        response = self._post_with_retry("/chat/completions", body)
        data = response.json()
        usage = data.get("usage", {})
        return Completion(
            content=data["choices"][0]["message"]["content"],
            model=data.get("model", self.settings.model),
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
        )

    def list_models(self) -> list[str]:
        response = self.http.get(f"{self.settings.base_url}/models", headers=self._headers())
        self._raise_for_status(response)
        return sorted(item["id"] for item in response.json().get("data", []))

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.settings.api_key}"}

    def _post_with_retry(self, path: str, body: dict[str, Any]) -> httpx.Response:
        url = self.settings.base_url + path
        for attempt in range(1, self.settings.max_attempts + 1):
            response: httpx.Response | None = None
            try:
                response = self.http.post(url, json=body, headers=self._headers())
            except httpx.TransportError as exc:
                if attempt == self.settings.max_attempts:
                    raise GroqError(f"Could not reach Groq: {exc}") from exc
            if response is not None and response.status_code not in RETRYABLE:
                self._raise_for_status(response)
                return response
            delay = retry_delay(response, attempt)
            status = response.status_code if response is not None else "network error"
            log.warning("Groq %s, attempt %s/%s, retrying in %.1fs", status, attempt,
                        self.settings.max_attempts, delay)  # fmt: skip
            if attempt < self.settings.max_attempts:
                time.sleep(delay)
        raise GroqError(f"Groq still failing after {self.settings.max_attempts} attempts")

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.status_code == 401:
            raise GroqError("Groq rejected the API key (401). Check GROQ_API_KEY.")
        if response.status_code == 404:
            raise GroqError(
                "Groq returned 404: the model may not exist on your plan. Set GROQ_MODEL to one "
                "listed by `python -m tools.ai_testgen --list-models`."
            )
        if response.status_code >= 400:
            raise GroqError(f"Groq error {response.status_code}: {response.text[:300]}")
