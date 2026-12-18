# GEO_TRADE Live API

The live API exposes read-only JSON queries against the MetaTrader 5 terminal connected to the Windows host running GEO_TRADE.

## Installation

```powershell
python -m pip install -e ".[api]"
```

MetaTrader 5 must be installed, logged in, and reachable from the same Windows machine. The Python package `MetaTrader5` is available only on Windows.

## Local configuration

No API key or authentication secret is required for the local API.

Optionally override the terminal executable path:

```powershell
$env:GEO_TRADE_MT5_PATH = "C:\Program Files\MetaTrader 5\terminal64.exe"
```

## Start the API

Run locally and keep the API bound to loopback:

```powershell
python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000
```

The local query console is available at `http://127.0.0.1:8000/docs`. It provides a dark editor, JSON response viewer, and JSON/CSV export without an API-key field.

## Endpoints

All endpoints are unauthenticated and intended for local access only.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | API process health |
| GET | `/api/v1/mt5/status` | Terminal connection and authentication state |
| GET | `/api/v1/mt5/account` | Account metrics |
| GET | `/api/v1/mt5/symbols` | Available instruments; supports `search` and `limit` |
| GET | `/api/v1/mt5/tick/{symbol}` | Latest bid, ask, last, volume and quote timestamp |\n| GET | `/api/v1/mt5/candles/{symbol}` | Broker OHLCV history; supports timeframe and limit |

Example request:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/mt5/tick/EURUSD"
```

## Operational and security boundaries

- Responses are JSON and represent the data available from the currently connected broker/server.
- A successful `/health` response confirms only that the API process is responding; use `/api/v1/mt5/status` to check MT5 connectivity.
- The current implementation opens and closes an MT5 session for each request. It is a request/response API, not a persistent streaming feed.
- The API has no authentication. It MUST remain bound to `127.0.0.1`; do not bind it to `0.0.0.0`, expose it through a public tunnel, or make it reachable from an untrusted network in this configuration.
- A hosted Lovable frontend cannot reach this localhost address. Remote integration requires a separately designed security layer, such as authenticated server-side access behind HTTPS and network controls.
- The account endpoint returns financial account metrics. Treat local machine access as trusted and do not expose this endpoint to other users or networks.

## Query console

The console accepts a compact GraphQL-style query. Each field is executed as a REST request and the responses are grouped in the result panel.

```graphql
query {
  status
  account
  symbols(limit: 100, search: "EUR")
  tick(symbol: "EURUSD")
  candles(symbol: "EURUSD", timeframe: "H1", limit: 300)
}
```

Supported fields:

- `status` — MT5 terminal connection and authentication status.
- `account` — account metrics.
- `symbols(limit: 100, search: "EUR")` — instrument catalog with optional limit and name filter.
- `tick(symbol: "EURUSD")` — latest quote for one instrument.
- `candles(symbol: "EURUSD", timeframe: "H1", limit: 300)` — OHLCV history from the connected broker. Supported timeframes: `M1`, `M5`, `M15`, `M30`, `H1`, `H4`, `D1`, `W1`, `MN1`; limit: 1–5000 bars.

Candle records include UTC `time`, `open`, `high`, `low`, `close`, `tick_volume`, `spread`, and `real_volume`. The console renders candle results as a chart or OHLCV table and includes them in CSV/JSON exports. History availability depends on the connected broker and MT5 terminal history settings; this is not universal market coverage.

The console sends requests directly to the local API without an API key. Keep the server bound to `127.0.0.1`.
