import os
from dataclasses import dataclass, field


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", "sqlite://"))
    jwt_secret: str = field(default_factory=lambda: os.getenv("JWT_SECRET", "dev-secret"))
    jwt_ttl_minutes: int = field(default_factory=lambda: int(os.getenv("JWT_TTL_MINUTES", "120")))
    supplier_url: str = field(
        default_factory=lambda: os.getenv("SUPPLIER_URL", "http://localhost:8003")
    )
    supplier_api_key: str = field(default_factory=lambda: os.getenv("SUPPLIER_API_KEY", ""))
    supplier_timeout: float = field(
        default_factory=lambda: float(os.getenv("SUPPLIER_TIMEOUT_SECONDS", "3"))
    )
    wallet_url: str = field(
        default_factory=lambda: os.getenv("WALLET_URL", "http://localhost:8002")
    )
    wallet_timeout: float = field(
        default_factory=lambda: float(os.getenv("WALLET_TIMEOUT_SECONDS", "5"))
    )
    internal_token: str = field(default_factory=lambda: os.getenv("INTERNAL_TOKEN", ""))
    admin_token: str = field(default_factory=lambda: os.getenv("ADMIN_TOKEN", ""))
    cors_origins: list[str] = field(
        default_factory=lambda: _csv(
            os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
        )
    )


settings = Settings()
