"""Per-environment test configuration.

TEST_ENV (default "local") selects tests/config/<env>.env. Real environment variables win over
the file, so CI or a developer can override a single value without editing it.
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


@dataclass(frozen=True)
class TestConfig:
    __test__ = False  # not a test class, despite the name

    env: str
    booking_url: str
    wallet_url: str
    supplier_url: str
    frontend_url: str
    admin_token: str
    internal_token: str
    supplier_api_key: str
    db_host: str
    db_port: int
    db_user: str
    db_password: str
    request_timeout: float
    demo_email: str
    demo_password: str
    headless: bool


def _flag(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes"}


@lru_cache(maxsize=1)
def load_config() -> TestConfig:
    env = os.getenv("TEST_ENV", "local")
    env_file = CONFIG_DIR / f"{env}.env"
    if not env_file.exists():
        raise FileNotFoundError(f"No config for TEST_ENV={env}: expected {env_file}")
    load_dotenv(env_file, override=False)
    get = os.environ.get
    return TestConfig(
        env=env,
        booking_url=get("BOOKING_URL", "http://localhost:8001"),
        wallet_url=get("WALLET_URL", "http://localhost:8002"),
        supplier_url=get("SUPPLIER_URL", "http://localhost:8003"),
        frontend_url=get("FRONTEND_URL", "http://localhost:3000"),
        admin_token=get("ADMIN_TOKEN", ""),
        internal_token=get("INTERNAL_TOKEN", ""),
        supplier_api_key=get("SUPPLIER_API_KEY", ""),
        db_host=get("DB_HOST", "127.0.0.1"),
        db_port=int(get("DB_PORT", "3307")),
        db_user=get("DB_USER", "travel"),
        db_password=get("DB_PASSWORD", ""),
        request_timeout=float(get("REQUEST_TIMEOUT", "15")),
        demo_email=get("DEMO_EMAIL", ""),
        demo_password=get("DEMO_PASSWORD", ""),
        headless=_flag(get("HEADLESS", "true")),
    )
