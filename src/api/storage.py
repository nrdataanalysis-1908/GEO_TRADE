from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo

import psycopg
from psycopg.rows import dict_row


class StorageUnavailable(RuntimeError):
    """Raised when the configured market-data store cannot be reached."""


_BRASILIA = ZoneInfo("America/Sao_Paulo")


def _postgres_url() -> str:
    return os.getenv("GEO_TRADE_DATABASE_URL", "").strip()


@contextmanager
def read_connection() -> Iterator[tuple[Any, str]]:
    """Yield a read-only connection and its backend name."""
    database_url = _postgres_url()
    if database_url:
        connection = None
        try:
            connection = psycopg.connect(
                database_url,
                connect_timeout=5,
                row_factory=dict_row,
                options="-c default_transaction_read_only=on",
            )
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
            yield connection, "postgresql"
        except psycopg.Error as exc:
            raise StorageUnavailable("Market-data store is unavailable") from exc
        finally:
            if connection is not None:
                connection.close()
        return

    raw_path = os.getenv("GEO_TRADE_DB_PATH", "").strip()
    if not raw_path:
        raise StorageUnavailable("Market-data store is not configured")
    path = Path(raw_path).expanduser().resolve()
    if not path.is_file():
        raise StorageUnavailable("Market-data store is unavailable")

    connection = None
    try:
        connection = sqlite3.connect(
            f"{path.as_uri()}?mode=ro", uri=True, timeout=5
        )
        connection.row_factory = sqlite3.Row
        yield connection, "sqlite"
    except sqlite3.Error as exc:
        raise StorageUnavailable("Market-data store is unavailable") from exc
    finally:
        if connection is not None:
            connection.close()


def ensure_schema(connection: Any, backend: str) -> None:
    if backend == "postgresql":
        rows = connection.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_name IN ('ativos', 'candles')
            """
        ).fetchall()
        available = {row["table_name"] for row in rows}
    else:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        available = {row["name"] for row in rows}
    if not {"ativos", "candles"}.issubset(available):
        raise StorageUnavailable("Market-data store schema is not ready")


def list_instruments(connection: Any, backend: str) -> list[dict[str, Any]]:
    if backend == "postgresql":
        rows = connection.execute(
            """
            SELECT c.symbol, COALESCE(a.description, '') AS description,
                   ARRAY_AGG(DISTINCT c.timeframe ORDER BY c.timeframe) AS timeframes,
                   MIN(c.timestamp_utc) AS first_candle_utc,
                   MAX(c.timestamp_utc) AS last_candle_utc, COUNT(*) AS candle_count
            FROM candles AS c
            LEFT JOIN ativos AS a ON a.symbol = c.symbol
            GROUP BY c.symbol, a.description ORDER BY c.symbol
            """
        ).fetchall()
        return [{
            "symbol": row["symbol"],
            "description": row["description"],
            "available_timeframes": list(row["timeframes"] or []),
            "first_candle_utc": row["first_candle_utc"],
            "last_candle_utc": row["last_candle_utc"],
            "candle_count": row["candle_count"],
        } for row in rows]

    rows = connection.execute(
        """
        SELECT c.symbol, COALESCE(a.description, '') AS description,
               GROUP_CONCAT(DISTINCT c.timeframe) AS timeframes,
               MIN(c.timestamp_utc) AS first_candle_utc,
               MAX(c.timestamp_utc) AS last_candle_utc, COUNT(*) AS candle_count
        FROM candles AS c
        LEFT JOIN ativos AS a ON a.symbol = c.symbol
        GROUP BY c.symbol, a.description ORDER BY c.symbol
        """
    ).fetchall()
    return [{
        "symbol": row["symbol"],
        "description": row["description"],
        "available_timeframes": sorted(
            value for value in (row["timeframes"] or "").split(",") if value
        ),
        "first_candle_utc": row["first_candle_utc"],
        "last_candle_utc": row["last_candle_utc"],
        "candle_count": row["candle_count"],
    } for row in rows]


def list_candles(
    connection: Any, backend: str, *, symbol: str, timeframe: str,
    start: Any = None, end: Any = None, limit: int,
) -> list[dict[str, Any]]:
    placeholder = "%s" if backend == "postgresql" else "?"
    clauses = [f"symbol = {placeholder}", f"timeframe = {placeholder}"]
    parameters: list[Any] = [symbol, timeframe]
    if start is not None:
        clauses.append(f"timestamp_utc >= {placeholder}")
        parameters.append(start if backend == "postgresql" else start.isoformat())
    if end is not None:
        clauses.append(f"timestamp_utc < {placeholder}")
        parameters.append(end if backend == "postgresql" else end.isoformat())
    parameters.append(limit)

    rows = connection.execute(
        f"""
        SELECT symbol, timeframe, timestamp_utc,
               open, high, low, close, tick_volume, spread, real_volume
        FROM candles WHERE {" AND ".join(clauses)}
        ORDER BY timestamp_utc ASC LIMIT {placeholder}
        """,
        parameters,
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        timestamp = item["timestamp_utc"]
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise StorageUnavailable("Stored candle timestamp is not timezone-aware")
        item["timestamp_brasilia"] = timestamp.astimezone(_BRASILIA)
        items.append(item)
    return items
