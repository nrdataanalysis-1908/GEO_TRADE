from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware


_SYMBOL_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,32}$")
_REQUIRED_TABLES = {"ativos", "candles"}


def _database_path() -> Path:
    raw_path = os.getenv("GEO_TRADE_DB_PATH", "").strip()
    if not raw_path:
        raise HTTPException(
            status_code=503,
            detail="Market-data store is not configured",
        )
    return Path(raw_path).expanduser().resolve()


def _connect_read_only() -> sqlite3.Connection:
    path = _database_path()
    if not path.is_file():
        raise HTTPException(
            status_code=503,
            detail="Market-data store is unavailable",
        )
    try:
        connection = sqlite3.connect(
            f"{path.as_uri()}?mode=ro",
            uri=True,
            timeout=5,
        )
        connection.row_factory = sqlite3.Row
        return connection
    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=503,
            detail="Market-data store is unavailable",
        ) from exc


def _utc_iso(value: datetime | None, field: str) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(
            status_code=422,
            detail=f"{field} must include a timezone offset",
        )
    return value.astimezone(timezone.utc).isoformat()


def _ensure_schema(connection: sqlite3.Connection) -> None:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    ).fetchall()
    available = {row["name"] for row in rows}
    if not _REQUIRED_TABLES.issubset(available):
        raise HTTPException(
            status_code=503,
            detail="Market-data store schema is not ready",
        )


app = FastAPI(
    title="GEO_TRADE API",
    version="1.0.0",
    description="Read-only API for validated GEO_TRADE market data.",
)

_origins = [
    origin.strip()
    for origin in os.getenv("GEO_TRADE_CORS_ORIGINS", "").split(",")
    if origin.strip()
]
if "*" in _origins:
    raise RuntimeError(
        "GEO_TRADE_CORS_ORIGINS must list explicit origins; wildcard is not allowed"
    )
if _origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=["Accept", "Content-Type"],
    )


@app.get("/health/live")
def liveness() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/health/ready")
def readiness() -> dict[str, str]:
    connection = _connect_read_only()
    try:
        _ensure_schema(connection)
        connection.execute("SELECT 1").fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=503,
            detail="Market-data store is not ready",
        ) from exc
    finally:
        connection.close()
    return {"status": "ready"}


@app.get("/v1/market/instruments")
def list_instruments() -> dict[str, list[dict[str, object]]]:
    connection = _connect_read_only()
    try:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT
                c.symbol,
                COALESCE(a.description, '') AS description,
                GROUP_CONCAT(DISTINCT c.timeframe) AS timeframes,
                MIN(c.timestamp_utc) AS first_candle_utc,
                MAX(c.timestamp_utc) AS last_candle_utc,
                COUNT(*) AS candle_count
            FROM candles AS c
            LEFT JOIN ativos AS a ON a.symbol = c.symbol
            GROUP BY c.symbol, a.description
            ORDER BY c.symbol
            """
        ).fetchall()
    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=503,
            detail="Unable to query market instruments",
        ) from exc
    finally:
        connection.close()

    items = [
        {
            "symbol": row["symbol"],
            "description": row["description"],
            "available_timeframes": sorted(
                value for value in (row["timeframes"] or "").split(",") if value
            ),
            "first_candle_utc": row["first_candle_utc"],
            "last_candle_utc": row["last_candle_utc"],
            "candle_count": row["candle_count"],
        }
        for row in rows
    ]
    return {"items": items}


@app.get("/v1/market/candles")
def list_candles(
    symbol: str = Query(..., min_length=1, max_length=32),
    timeframe: Literal["M1", "H1"] = "M1",
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(500, ge=1, le=5000),
) -> dict[str, object]:
    if not _SYMBOL_PATTERN.fullmatch(symbol):
        raise HTTPException(
            status_code=422,
            detail="symbol contains unsupported characters",
        )

    start_utc = _utc_iso(start, "start")
    end_utc = _utc_iso(end, "end")
    if start_utc and end_utc and end_utc <= start_utc:
        raise HTTPException(
            status_code=422,
            detail="end must be later than start",
        )

    clauses = ["symbol = ?", "timeframe = ?"]
    parameters: list[object] = [symbol, timeframe]
    if start_utc:
        clauses.append("timestamp_utc >= ?")
        parameters.append(start_utc)
    if end_utc:
        clauses.append("timestamp_utc < ?")
        parameters.append(end_utc)
    parameters.append(limit)

    connection = _connect_read_only()
    try:
        _ensure_schema(connection)
        rows = connection.execute(
            f"""
            SELECT
                symbol, timeframe, timestamp_utc, timestamp_brasilia,
                open, high, low, close, tick_volume, spread, real_volume
            FROM candles
            WHERE {" AND ".join(clauses)}
            ORDER BY timestamp_utc ASC
            LIMIT ?
            """,
            parameters,
        ).fetchall()
    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=503,
            detail="Unable to query market candles",
        ) from exc
    finally:
        connection.close()

    items = [dict(row) for row in rows]
    return {
        "items": items,
        "limit": limit,
        "returned": len(items),
    }
