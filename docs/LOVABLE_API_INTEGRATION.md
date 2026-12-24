# Lovable integration handoff — GEO_TRADE API

## Purpose

This document is the implementation contract for connecting the GEO_TRADE web interface to the authenticated FastAPI service that reads live data from the locally running MetaTrader 5 terminal.

It is an integration specification, not authorization to redesign the product. Preserve the existing GEO_TRADE interface, visual identity, navigation, page structure, and current user workflows. Implement only the API connectivity and the UI states required to represent real API data accurately.

## System topology

```text
GEO_TRADE frontend (Lovable)
        |
        | HTTPS; invoke server-side function
        v
Lovable/Supabase Edge Function (backend proxy)
        |
        | HTTPS + X-API-Key
        v
Cloudflare Tunnel public hostname
        |
        | encrypted tunnel to origin
        v
FastAPI on the GEO_TRADE host (127.0.0.1:8001)
        |
        v
MetaTrader 5 desktop terminal + authenticated broker session
```

The browser must communicate with the Edge Function only. It must never call the Cloudflare origin directly and must never receive the GEO_TRADE API key.

## Runtime configuration and secrets

Configure these values as server-side Edge Function secrets:

- `GEO_TRADE_API_BASE_URL`: the current HTTPS base URL of the Cloudflare Tunnel, without a trailing slash.
- `GEO_TRADE_API_KEY`: the API key configured in the environment of the FastAPI/Uvicorn process.

Do not commit either value. Do not place the API key in frontend source, browser storage, public environment variables, query parameters, logs, analytics, or error messages. Do not ask the user to paste the key into the browser.

The currently tested URL was a Cloudflare Quick Tunnel and is temporary. It can change when the tunnel process restarts. Do not hardcode that temporary hostname in source code or this repository. Update the server-side `GEO_TRADE_API_BASE_URL` secret whenever the active tunnel hostname changes. A stable named tunnel can be configured separately later.

The FastAPI origin is bound to `127.0.0.1:8001). Keep it bound to localhost behind Cloudflare Tunnel; do not expose Uvicorn on `0.0.0.0`.

## API contract

All paths below are relative to `GEO_TRADE_API_BASE_URL`.

### Public health check

- `GET /health`
- No API key required.
- Response: `{"status":"ok","service":"geotrade-api"}`.
- This checks only the API process. It does not prove that MT5 is connected or authenticated.

### Authenticated MT5 endpoints

Every request must include the server-side header:

```http
X-API-Key: <GEO_TRADE_API_KEY>
```

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/mt5/status` | Terminal connectivity and account authentication status |
| GET | `/api/v1/mt5/account` | Account metrics |
| GET | `/api/v1/mt5/symbols?limit=500&search=...` | Instrument catalog, optional search and limit |
| GET | `/api/v1/mt5/tick/{symbol}` | Latest quote for a symbol |
| GET | `/api/v1/mt5/candles/{symbol}?timeframe=H1&limit=300` | OHLCV candles |

Supported candle timeframes: `M1`, `M5`, `M15`, `M30`, `H1`, `H4`, `D1`, `W1`, `MN1`. Candle limit is 1–5000; default 300. Symbols limit is 1–5000; default 500. Symbol search is optional.

### Response fields

- `status`: `connected`, `authenticated`, `terminal`, `company`, `server`, `observed_at_utc`.
- `account`: `login`, `server`, `company`, `currency`, `leverage`, `balance`, `equity`, `margin`, `free_margin`, `profit`, `observed_at_utc`. Treat account and financial values as sensitive; return them only to an authorized user/session.
- `symbols`: `count`, `returned`, `instruments[]`, `observed_at_utc`. Each instrument may contain `name`, `description`, `visible`, `currency_base`, `currency_profit`, `currency_margin`, `path`.
- `tick`: `symbol`, `time`, `time_msc`, `bid`, `ask`, `last`, `volume`, `volume_real`, `flags`, `observed_at_utc`.
- `candles`: `symbol`, `timeframe`, `count`, `candles[]`, `source`, `observed_at_utc`. Each candle contains `time`, `open`, `high`, `low`, `close`, `tick_volume`, `spread`, `real_volume`.

Use the returned field names and numeric types as the source of truth. Do not fabricate quotes, candle history, account values, connectivity, or timestamps. Render unavailable data as unavailable, not as zero.

## Edge Function requirements

Implement one server-side proxy function (for example, `geotrade-proxy`) that:

1. Accepts only an allowlisted operation: `health`, `status`, `account`, `symbols`, `tick`, or `candles`.
2. Validates and encodes path parameters such as `symbol`; validates query parameters and timeframe against the contract above.
3. Builds the upstream URL from `GEO_TRADE_API_BASE_URL`; never accepts an arbitrary upstream URL from the browser.
4. Adds `X-API-Key` from the server-side secret for authenticated operations. Do not add the key for `health`.
5. Uses a bounded upstream timeout and returns a normalized, safe error response without disclosing secrets, internal host details, or stack traces.
6. Preserves meaningful upstream HTTP status codes, particularly 401, 429, and 503. Forward `Retry-After` for 429 when present.
7. Applies the application's existing authentication/authorization policy before returning account or market data. Do not make private account data anonymously accessible.
8. Restricts CORS to the deployed GEO_TRADE frontend origin(s), if CORS is needed by the function. The FastAPI service itself intentionally does not enable arbitrary browser CORS.
9. Never log the API key or full authorization headers.

Suggested browser-to-function contract: send a JSON body with an allowlisted `operation` and only the parameters needed for that operation. The function maps that operation to the fixed upstream paths above. Do not let callers choose arbitrary methods, headers, or upstream paths.

## Frontend behavior

- Replace placeholder/demo values only where the existing GEO_TRADE interface is intended to show live API data.
- Keep the existing visual system and layout. Do not redesign, rename navigation, remove sections, or change unrelated components.
- Provide explicit states for loading, connected, disconnected, authentication failure, rate limited, and service unavailable.
- Distinguish API process health (`/health`) from MT5 connection/authentication (`/api/v1/mt5/status`).
- Display the data observation timestamp when available. Do not label stale data as live.
- Avoid aggressive polling. Respect the API's limit of 120 authenticated requests per 60 seconds per API key and use a conservative refresh interval with request deduplication.
- Do not request account details unless the relevant authorized view needs them.
- Keep the existing manual Query Console key-entry behavior local-only if that console is used independently; do not reuse it as the deployed application's credential mechanism.

## Error handling

- `401`: server-side key missing/invalid or rejected; show an authentication/configuration error without exposing the key.
- `429`: rate limit reached; respect `Retry-After` and pause retries.
- `503`: API authentication is not configured, MT5 is unavailable, or upstream data cannot be read; distinguish service/terminal unavailability from an empty dataset.
- Network timeout / Cloudflare 5xx: show the API as unreachable and allow a controlled retry. Do not silently substitute mock data.

## Acceptance criteria

1. The browser makes requests only to the server-side proxy, never directly to the Cloudflare API hostname.
2. No API key appears in browser bundles, browser network requests, local/session storage, or client logs.
3. The proxy can retrieve `status` and reports the actual MT5 response.
4. The proxy can retrieve symbols, a tick, and candles using the documented parameter constraints.
5. Account data remains protected by the application's authorization policy.
6. Loading, unavailable, unauthorized, rate-limited, and successful states are represented accurately.
7. Existing GEO_TRADE visual design and unrelated functionality remain unchanged.
8. No mock data is presented as live market data.

## Operational dependency

The Cloudflare Quick Tunnel and the Windows host are not an always-on production service. The Windows machine, MetaTrader 5 terminal, FastAPI process, and `cloudflared` process must remain running. If the Quick Tunnel is restarted, its public hostname may change and the server-side `GEO_TRADE_API_BASE_URL` secret must be updated. A stable named Cloudflare Tunnel is a later infrastructure hardening step.
