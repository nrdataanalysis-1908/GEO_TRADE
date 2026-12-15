from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from src.api.storage import (
    StorageUnavailable,
    ensure_schema,
    list_candles as query_candles,
    list_instruments as query_instruments,
    read_connection,
)


_SYMBOL_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,32}$")

app = FastAPI(
    title="GEO_TRADE API",
    version="1.1.0",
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


def _utc_datetime(value: datetime | None, field: str) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(
            status_code=422,
            detail=f"{field} must include a timezone offset",
        )
    return value.astimezone(timezone.utc)


@app.get("/health/live")
def liveness() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/health/ready")
def readiness() -> dict[str, str]:
    try:
        with read_connection() as (connection, backend):
            ensure_schema(connection, backend)
            if backend == "postgresql":
                connection.execute("SELECT 1").fetchone()
            else:
                connection.execute("SELECT 1").fetchone()
    except StorageUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"status": "ready"}


@app.get("/v1/market/instruments")
def list_instruments() -> dict[str, list[dict[str, object]]]:
    try:
        with read_connection() as (connection, backend):
            ensure_schema(connection, backend)
            items = query_instruments(connection, backend)
    except StorageUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Unable to query market instruments",
        ) from exc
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

    start_utc = _utc_datetime(start, "start")
    end_utc = _utc_datetime(end, "end")
    if start_utc and end_utc and end_utc <= start_utc:
        raise HTTPException(
            status_code=422,
            detail="end must be later than start",
        )

    try:
        with read_connection() as (connection, backend):
            ensure_schema(connection, backend)
            items = query_candles(
                connection,
                backend,
                symbol=symbol,
                timeframe=timeframe,
                start=start_utc,
                end=end_utc,
                limit=limit,
            )
    except StorageUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Unable to query market candles",
        ) from exc

    return {
        "items": items,
        "limit": limit,
        "returned": len(items),
    }
