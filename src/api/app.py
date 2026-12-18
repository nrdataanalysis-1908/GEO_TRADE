"""Authenticated REST API for live MetaTrader 5 data.

Run with:
    GEO_TRADE_API_KEY="<strong-secret>" uvicorn src.api.app:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import hmac
import os
import threading
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query

from src.mt5_session import initialize_session

app = FastAPI(
    title="GEO_TRADE API",
    version="0.1.0",
    description="Authenticated REST access to the connected MetaTrader 5 terminal.",
)

_MT5_LOCK = threading.RLock()
_DEFAULT_TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"


def _authorize(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    expected = os.getenv("GEO_TRADE_API_KEY", "")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured. Set GEO_TRADE_API_KEY.",
        )
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")


def _open_mt5():
    try:
        import MetaTrader5 as mt5
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="MetaTrader5 Python package is unavailable on this host.",
        ) from exc

    terminal_path = os.getenv("GEO_TRADE_MT5_PATH", _DEFAULT_TERMINAL)
    if not initialize_session(mt5, terminal_path):
        raise HTTPException(
            status_code=503,
            detail=f"MetaTrader 5 is unavailable or not authenticated: {mt5.last_error()}",
        )
    return mt5


def _serialize_time(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(float(value), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return None


@app.get("/health", dependencies=[Depends(_authorize)])
def health() -> dict[str, str]:
    """API process health; does not imply that the MT5 terminal is connected."""
    return {"status": "ok", "service": "geotrade-api"}


@app.get("/api/v1/mt5/status", dependencies=[Depends(_authorize)])
def mt5_status() -> dict[str, Any]:
    with _MT5_LOCK:
        mt5 = _open_mt5()
        try:
            terminal = mt5.terminal_info()
            account = mt5.account_info()
            if terminal is None:
                raise HTTPException(
                    status_code=503,
                    detail=f"Unable to read terminal status: {mt5.last_error()}",
                )
            return {
                "connected": bool(getattr(terminal, "connected", False)),
                "authenticated": account is not None,
                "terminal": getattr(terminal, "name", None),
                "company": getattr(terminal, "company", None),
                "server": getattr(account, "server", None) if account else None,
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            mt5.shutdown()


@app.get("/api/v1/mt5/account", dependencies=[Depends(_authorize)])
def mt5_account() -> dict[str, Any]:
    with _MT5_LOCK:
        mt5 = _open_mt5()
        try:
            account = mt5.account_info()
            if account is None:
                raise HTTPException(
                    status_code=503,
                    detail=f"Account information is unavailable: {mt5.last_error()}",
                )
            # Sensitive credentials are never returned. This endpoint is API-key protected.
            return {
                "login": getattr(account, "login", None),
                "server": getattr(account, "server", None),
                "company": getattr(account, "company", None),
                "currency": getattr(account, "currency", None),
                "leverage": getattr(account, "leverage", None),
                "balance": getattr(account, "balance", None),
                "equity": getattr(account, "equity", None),
                "margin": getattr(account, "margin", None),
                "free_margin": getattr(account, "margin_free", None),
                "profit": getattr(account, "profit", None),
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            mt5.shutdown()


@app.get("/api/v1/mt5/symbols", dependencies=[Depends(_authorize)])
def mt5_symbols(
    search: str | None = Query(default=None, min_length=1, max_length=64),
    limit: int = Query(default=500, ge=1, le=5000),
) -> dict[str, Any]:
    with _MT5_LOCK:
        mt5 = _open_mt5()
        try:
            symbols = mt5.symbols_get()
            if symbols is None:
                raise HTTPException(
                    status_code=503,
                    detail=f"Unable to retrieve instrument catalog: {mt5.last_error()}",
                )
            normalized = search.casefold() if search else None
            rows = [
                {
                    "name": item.name,
                    "description": getattr(item, "description", None),
                    "visible": bool(getattr(item, "visible", False)),
                    "currency_base": getattr(item, "currency_base", None),
                    "currency_profit": getattr(item, "currency_profit", None),
                    "currency_margin": getattr(item, "currency_margin", None),
                    "path": getattr(item, "path", None),
                }
                for item in symbols
                if normalized is None or normalized in item.name.casefold()
            ]
            return {
                "count": len(rows),
                "returned": min(len(rows), limit),
                "instruments": rows[:limit],
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            mt5.shutdown()


@app.get("/api/v1/mt5/tick/{symbol}", dependencies=[Depends(_authorize)])
def mt5_tick(symbol: str) -> dict[str, Any]:
    with _MT5_LOCK:
        mt5 = _open_mt5()
        try:
            if not mt5.symbol_select(symbol, True):
                raise HTTPException(
                    status_code=404,
                    detail=f"Instrument '{symbol}' is unavailable: {mt5.last_error()}",
                )
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                raise HTTPException(
                    status_code=503,
                    detail=f"No current quote available for '{symbol}': {mt5.last_error()}",
                )
            return {
                "symbol": symbol,
                "time": _serialize_time(getattr(tick, "time", None)),
                "time_msc": getattr(tick, "time_msc", None),
                "bid": getattr(tick, "bid", None),
                "ask": getattr(tick, "ask", None),
                "last": getattr(tick, "last", None),
                "volume": getattr(tick, "volume", None),
                "volume_real": getattr(tick, "volume_real", None),
                "flags": getattr(tick, "flags", None),
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            mt5.shutdown()
