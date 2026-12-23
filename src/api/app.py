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
from fastapi.responses import HTMLResponse, Response

from src.mt5_session import initialize_session

app = FastAPI(
    title="GEO_TRADE | Market Intelligence API",
    version="0.1.0",
    description=(
        "NR TECH financial-market data interface. "
        "Authenticated REST access to the connected MetaTrader 5 terminal."
    ),
    docs_url=None,
    redoc_url=None,
)

_MT5_LOCK = threading.RLock()
_DEFAULT_TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"

_FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="globe" x1="12%" y1="8%" x2="88%" y2="92%">
      <stop offset="0" stop-color="#8BEAFF"/>
      <stop offset="0.48" stop-color="#168BFF"/>
      <stop offset="1" stop-color="#0750C8"/>
    </linearGradient>
    <linearGradient id="shine" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#FFFFFF" stop-opacity=".72"/>
      <stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <circle cx="32" cy="32" r="28" fill="#061321" stroke="#60E6FF" stroke-width="1.5"/>
  <circle cx="32" cy="32" r="23" fill="url(#globe)"/>
  <path d="M9 32h46M32 9c-8 7-12 15-12 23s4 16 12 23m0-46c8 7 12 15 12 23s-4 16-12 23M13 21h38M13 43h38" fill="none" stroke="#DDF8FF" stroke-opacity=".8" stroke-width="1.6" stroke-linecap="round"/>
  <path d="M18 16c8-6 18-8 27-4" fill="none" stroke="url(#shine)" stroke-width="3" stroke-linecap="round"/>
</svg>"""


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


@app.get("/favicon.svg", include_in_schema=False)
def favicon() -> Response:
    """Compact blue globe favicon for the browser tab."""
    return Response(content=_FAVICON_SVG, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/docs", include_in_schema=False)
def branded_docs() -> HTMLResponse:
    """Branded interactive API reference using the GEO_TRADE visual identity."""
    html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#05080D">
  <title>GEO_TRADE | API Console</title>
  <link rel="icon" type="image/svg+xml" href="/favicon.svg?v=2">
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
  <style>
    :root { color-scheme: dark; --bg:#05080D; --panel:#0A111B; --panel2:#0D1926; --cyan:#60E6FF; --blue:#079BFF; --line:rgba(96,230,255,.22); --muted:#91A9B9; }
    * { box-sizing:border-box; }
    html, body { margin:0; min-height:100%; background:var(--bg); color:#EAF8FF; font-family:Inter,Segoe UI,Arial,sans-serif; }
    body { background-image:radial-gradient(ellipse at 80% 0%,rgba(0,153,255,.12),transparent 38%),linear-gradient(180deg,#05080D 0%,#07101A 100%); }
    .brand-shell { max-width:1440px; margin:0 auto; padding:26px 34px 8px; }
    .brand-card { position:relative; overflow:hidden; border:1px solid var(--line); border-radius:18px; background:#050B13; box-shadow:0 0 38px rgba(0,153,255,.10),inset 0 0 28px rgba(96,230,255,.035); }
    .brand-card img { display:block; width:100%; max-height:260px; object-fit:cover; object-position:center; }
    .brand-meta { display:flex; align-items:center; justify-content:space-between; gap:16px; padding:13px 20px; border-top:1px solid var(--line); background:rgba(5,12,20,.94); }
    .brand-meta strong { color:var(--cyan); font-size:12px; letter-spacing:2.8px; }
    .brand-meta span { color:var(--muted); font-size:11px; letter-spacing:1.8px; }
    .live-dot { display:inline-block; width:7px; height:7px; margin-right:8px; border-radius:50%; background:#39E6A5; box-shadow:0 0 12px #39E6A5; }
    #swagger-ui { max-width:1440px; margin:0 auto; padding:10px 34px 50px; }
    .swagger-ui, .swagger-ui .info, .swagger-ui .scheme-container, .swagger-ui .opblock-tag, .swagger-ui section.models { color:#EAF8FF; }
    .swagger-ui .topbar { display:none; }
    .swagger-ui .info { margin:24px 0 28px; }
    .swagger-ui .info .title { color:#F1FAFF; font-size:30px; letter-spacing:1px; }
    .swagger-ui .info p, .swagger-ui .info li, .swagger-ui .markdown p { color:#A9C0CF; }
    .swagger-ui .info a, .swagger-ui a { color:var(--cyan); }
    .swagger-ui .scheme-container, .swagger-ui .opblock, .swagger-ui section.models { background:var(--panel); border:1px solid var(--line); border-radius:12px; box-shadow:0 8px 28px rgba(0,0,0,.22); }
    .swagger-ui .opblock-tag { border-bottom:1px solid var(--line); color:var(--cyan); font-size:17px; }
    .swagger-ui .opblock .opblock-summary { border-color:rgba(96,230,255,.13); }
    .swagger-ui .opblock .opblock-summary-description, .swagger-ui .opblock .opblock-summary-path, .swagger-ui .opblock .opblock-summary-method { color:#EAF8FF; }
    .swagger-ui .opblock.opblock-get { background:rgba(0,153,255,.075); border-color:rgba(0,163,255,.45); }
    .swagger-ui .opblock.opblock-get .opblock-summary-method { background:#087FC8; }
    .swagger-ui .opblock .opblock-section-header { background:#0D1B2A; box-shadow:none; }
    .swagger-ui .opblock .opblock-section-header h4, .swagger-ui label, .swagger-ui .tab li, .swagger-ui .response-col_status { color:#DDF6FF; }
    .swagger-ui table thead tr td, .swagger-ui table thead tr th { color:var(--cyan); border-bottom:1px solid var(--line); }
    .swagger-ui table tbody tr td { color:#C4D7E3; border-bottom:1px solid rgba(96,230,255,.08); }
    .swagger-ui input, .swagger-ui select, .swagger-ui textarea { background:#050B13; color:#EAF8FF; border:1px solid rgba(96,230,255,.3); border-radius:6px; }
    .swagger-ui .btn { border-radius:6px; }
    .swagger-ui .btn.execute { background:linear-gradient(100deg,#087FC8,#00A9D8); border:0; color:white; box-shadow:0 0 16px rgba(0,163,255,.2); }
    .swagger-ui .btn.authorize { color:var(--cyan); border-color:var(--cyan); }
    .swagger-ui .authorization__btn svg { fill:var(--cyan); }
    .swagger-ui .model-box, .swagger-ui .model-container { background:#08131F; }
    .swagger-ui .highlight-code, .swagger-ui .microlight { background:#03070C !important; color:#BCEEFF !important; }
    .swagger-ui .response, .swagger-ui .responses-inner { background:#08131F; }
    .swagger-ui .copy-to-clipboard { background:#10263A; }
    .swagger-ui .markdown code, .swagger-ui code { color:#8FEAFF; }
    .swagger-ui .parameter__name, .swagger-ui .parameter__type { color:#EAF8FF; }
    .swagger-ui .servers-title, .swagger-ui .servers label { color:var(--muted); }
    @media(max-width:700px) { .brand-shell{padding:12px 12px 4px}.brand-card img{max-height:180px;object-fit:contain}.brand-meta{align-items:flex-start;flex-direction:column}#swagger-ui{padding:8px 12px 32px}.swagger-ui .info .title{font-size:23px} }
  </style>
</head>
<body>
  <header class="brand-shell">
    <div class="brand-card">
      <img src="https://raw.githubusercontent.com/nrdataanalysis-1908/GEO_TRADE/feature/geotrade-live-api/docs/assets/geotrade-hero.svg" alt="GEO_TRADE NR TECH — financial data engineering with global market globe">
      <div class="brand-meta">
        <strong>NR TECH&nbsp; / &nbsp;MARKET INTELLIGENCE</strong>
        <span><i class="live-dot"></i>API REFERENCE&nbsp; · &nbsp;INTERACTIVE CONSOLE</span>
      </div>
    </div>
  </header>
  <main id="swagger-ui"></main>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    window.onload = function () {
      window.ui = SwaggerUIBundle({
        url: "/openapi.json",
        dom_id: "#swagger-ui",
        deepLinking: true,
        displayRequestDuration: true,
        filter: true,
        persistAuthorization: true,
        docExpansion: "list",
        defaultModelsExpandDepth: -1,
        displayOperationId: false,
        tryItOutEnabled: true,
        presets: [SwaggerUIBundle.presets.apis],
        layout: "BaseLayout"
      });
    };
  </script>
</body>
</html>"""
    return HTMLResponse(content=html)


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
