"""SQLAlchemy engine/session helpers shared by the services."""

import logging
import time
from collections.abc import Iterator

from sqlalchemy import DateTime, Engine, create_engine, text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Session, sessionmaker

log = logging.getLogger("db")

# MySQL DATETIME drops fractions of a second; ordering "newest first" needs microseconds.
PreciseDateTime = DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):  # imports in unit tests / tooling; no pool tuning needed
        return create_engine(url)
    return create_engine(url, pool_pre_ping=True, pool_size=20, max_overflow=30, pool_recycle=1800)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def wait_for_database(engine: Engine, attempts: int = 60, delay: float = 1.0) -> None:
    """Block until MySQL accepts connections (containers start in parallel)."""
    for attempt in range(1, attempts + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001 - any connection failure means "retry"
            log.info("database not ready (attempt %s/%s): %s", attempt, attempts, exc)
            time.sleep(delay)
    raise RuntimeError("database did not become available")


def session_dependency(factory: sessionmaker[Session]):
    """Build a FastAPI dependency that yields one session per request."""

    def _get_session() -> Iterator[Session]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    return _get_session
