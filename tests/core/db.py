"""Read-only MySQL helper for DB verification tests.

Opens a short-lived connection per query: simple, and safe under pytest-xdist (no connection
shared between workers). Every service has its own database; helpers name the one they read.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any

import allure
import pymysql
from pymysql.cursors import DictCursor

from tests.core.config import TestConfig

BOOKING_DB, WALLET_DB, SUPPLIER_DB = "booking_db", "wallet_db", "supplier_db"


class Database:
    def __init__(self, config: TestConfig) -> None:
        self.config = config

    @contextmanager
    def _connect(self, database: str) -> Iterator[pymysql.connections.Connection]:
        conn = pymysql.connect(
            host=self.config.db_host,
            port=self.config.db_port,
            user=self.config.db_user,
            password=self.config.db_password,
            database=database,
            cursorclass=DictCursor,
            autocommit=True,
            connect_timeout=5,
        )
        try:
            yield conn
        finally:
            conn.close()

    def query(self, database: str, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with allure.step(f"SQL {database}: {sql}"), self._connect(database) as conn:
            with conn.cursor() as cursor:
                cursor.execute(sql, params)
                rows = list(cursor.fetchall())
            allure.attach(str(rows)[:4000], "rows", allure.attachment_type.TEXT)
            return rows

    def one(self, database: str, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        rows = self.query(database, sql, params)
        assert len(rows) <= 1, f"expected at most one row, got {len(rows)}"
        return rows[0] if rows else None

    def ping(self) -> None:
        self.query(BOOKING_DB, "SELECT 1 AS ok")

    # ---------------------------------------------------------------- booking_db
    def booking(self, booking_id: str) -> dict[str, Any] | None:
        row = self.one(BOOKING_DB, "SELECT * FROM bookings WHERE id = %s", (booking_id,))
        if row and isinstance(row.get("details"), str):
            row["details"] = json.loads(row["details"])  # PyMySQL returns JSON columns as text
        return row

    def bookings_for_agent(self, agent_id: str) -> list[dict[str, Any]]:
        return self.query(
            BOOKING_DB,
            "SELECT * FROM bookings WHERE agent_id = %s ORDER BY created_at",
            (agent_id,),
        )

    def passengers(self, booking_id: str) -> list[dict[str, Any]]:
        return self.query(
            BOOKING_DB, "SELECT * FROM passengers WHERE booking_id = %s ORDER BY id", (booking_id,)
        )

    # ---------------------------------------------------------------- wallet_db
    def wallet_balance(self, agent_id: str) -> Decimal | None:
        row = self.one(WALLET_DB, "SELECT balance FROM wallets WHERE agent_id = %s", (agent_id,))
        return None if row is None else row["balance"]

    def ledger(self, agent_id: str, booking_ref: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM ledger_entries WHERE agent_id = %s"
        params: tuple[Any, ...] = (agent_id,)
        if booking_ref is not None:
            sql += " AND booking_ref = %s"
            params += (booking_ref,)
        return self.query(WALLET_DB, sql + " ORDER BY id", params)

    # ---------------------------------------------------------------- supplier_db
    def flight(self, flight_id: str) -> dict[str, Any] | None:
        return self.one(SUPPLIER_DB, "SELECT * FROM flights WHERE id = %s", (flight_id,))
