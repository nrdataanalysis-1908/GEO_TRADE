# GEO_TRADE Live API

The live API exposes read-only JSON queries against the MetaTrader 5 terminal connected to the Windows host running GEO_TRADE.

## Installation

```powershell
python -m pip install -e ".[api]"
```

MetaTrader 5 must be installed, logged in, and reachable from the same Windows machine. The Python package `MetaTrader5` is available only on Windows.

## Configure authentication

Set a strong, private API key in the current PowerShell session:

```powershell
$env:GEO_TRADE_API_KEY = "REPLACE_WITH_A_LONG_RANDOM_SECRET"
```

Optionally override the terminal executable path:

```powershell
$env:GEO_TRADE_MT5_PATH = "C:\Program Files\MetaTrader 5\terminal64.exe"
```

Do not commit the API key to Git, place it in frontend source code, or expose it in browser JavaScript.

## Start the API

For local development only:

```powershell
python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000
```

The local query console is available at `http://127.0.0.1:8000/docs`. It provides a dark editor, JSON response viewer, and JSON/CSV export.

## Endpoints

All endpoints require the `X-API-Key` request header.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | API process health |
| GET | `/api/v1/mt5/status` | Terminal connection and authentication state |
| GET | `/api/v1/mt5/account` | Account metrics (protected) |
| GET | `/api/v1/mt5/symbols` | Available instruments; supports `search` and `limit` |
| GET | `/api/v1/mt5/tick/{symbol}` | Latest bid, ask, last, volume and quote timestamp |

Example request:

```powershell
$headers = @{ "X-API-Key" = $env:GEO_TRADE_API_KEY }
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/mt5/tick/EURUSD" -Headers $headers
```

## Operational and security boundaries

- Responses are JSON and represent the data available from the currently connected broker/server.
- A successful `/health` response confirms only that the API process is responding; use `/api/v1/mt5/status` to check MT5 connectivity.
- The current implementation opens and closes an MT5 session for each request. It is a request/response API, not a persistent streaming feed.
- The API key is a first protective layer, not a substitute for HTTPS, network restrictions, secret rotation, rate limiting, and production-grade identity management.
- Keep the API bound to `127.0.0.1` during local development. A hosted Lovable frontend cannot reach this localhost address. Remote integration requires a deliberately configured HTTPS reverse proxy or private tunnel, with authentication and network controls.
- Never expose the MT5 terminal or account credentials to the browser. The frontend should call the protected API through a server-side integration layer.


## Query console

The console accepts a compact GraphQL-style query. Each field is executed as an authenticated REST request and the responses are grouped in the result panel.

```graphql
query {
  status
  account
  symbols(limit: 100, search: "EUR")
  tick(symbol: "EURUSD")
}
```

Supported fields:

- `status` — MT5 terminal connection and authentication status.
- `account` — protected account metrics.
- `symbols(limit: 100, search: "EUR")` — instrument catalog with optional limit and name filter.
- `tick(symbol: "EURUSD")` — latest quote for one instrument.

The API key is entered in the local console and sent in the `X-API-Key` header. It is not embedded in the query or exported response. Keep the console bound to localhost; do not expose it as a public frontend.
