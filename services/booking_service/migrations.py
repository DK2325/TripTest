"""Additive schema changes for databases created by an older build.

`create_all` creates missing tables but never alters existing ones. Each step here is
idempotent: it checks the live schema first, so it is safe on every start. A team setup would
use Alembic; for a handful of additive columns this keeps the stack dependency-free.
"""

import logging

from sqlalchemy import Engine, inspect, text

log = logging.getLogger("migrations")

ADDED_COLUMNS: list[tuple[str, str, str]] = [
    # (table, column, DDL type)
    ("bookings", "modification_count", "INTEGER NOT NULL DEFAULT 0"),
]


def apply(engine: Engine) -> None:
    for table, column, ddl in ADDED_COLUMNS:
        existing = {c["name"] for c in inspect(engine).get_columns(table)}
        if column in existing:
            continue
        with engine.begin() as connection:
            connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        log.info("added column %s.%s", table, column)
