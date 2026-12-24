# GEO_TRADE API security

## Authentication

The MT5 data routes require the `X-API-Key` request header:

- `GET /api/v1/mt5/status`
- `GET /api/v1/mt5/account`
- `GET /api/v1/mt5/symbols`
- `GET /api/v1/mt5/tick/{symbol}`
- `GET /api/v1/mt5/candles/{symbol}`

`GET /health` remains public and reports process health only. It does not report MT5 connectivity or account information.

The server reads `GEO_TRADE_API_KEY` from its environment for each protected request. A missing or shorter-than-32-character server key fails closed with HTTP 503. A missing or incorrect request key returns HTTP 401. Key comparison uses `secrets.compare_digest`.

## Generate and configure a key (Windows PowerShell)

Run in the same PowerShell session that will start Uvicorn:

```powershell
$env:GEO_TRADE_API_KEY = (python -c "import secrets; print(secrets.token_urlsafe(48))")
Set-Clipboard -Value $env:GEO_TRADE_API_KEY
Write-Host "API key generated and copied to clipboard."
python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000
```

Do not commit the key, put it in a `.env` tracked by Git, include it in a public frontend bundle, or paste it into client-side JavaScript. The Query Console accepts a key in its password field for a local/manual session; it does not persist the value.

## Lovable integration

For a deployed Lovable application, store the key as a server-side secret and call GEO_TRADE from a Lovable Edge Function or other backend proxy. The proxy should add the `X-API-Key` header when calling GEO_TRADE and return only the data needed by the browser. Never expose `GEO_TRADE_API_KEY` in browser code, public environment variables, or frontend network configuration.

CORS is intentionally not opened to arbitrary origins. A server-side proxy avoids exposing the credential and does not require browser CORS access to the MT5 API.

## Operational notes

- Keep the API bound to `127.0.0.1` behind Cloudflare Tunnel; do not bind Uvicorn to `0.0.0.0` for this setup.
- Keep the MT5 terminal and host machine running while the tunnel is active.
- Rotate the key if it is disclosed. Restart the API process after changing the environment variable.
- Authenticated MT5 routes enforce an in-memory fixed-window sliding log of 120 requests per API key per 60 seconds. Excess requests receive HTTP 429 and a `Retry-After` header. The limiter stores only a SHA-256 fingerprint of the configured key, not the key itself.
- The limiter is process-local and resets when the API restarts. It is suitable as a protective baseline for a single local API process, not as a distributed quota across multiple workers or hosts.
- Add centralized monitoring and a managed identity/secret rotation process before broader production use.
