# GEO_TRADE Platform API Contract

Status: proposed implementation contract  
Version: v1  
Audience: GEO_TRADE backend, Lovable frontend, research publication workflow

## Purpose

Expose validated market data and reproducible research outputs through a stable, read-only HTTP API. The API is a presentation boundary; it must not contain MetaTrader terminal control, broker credentials, order execution, or research calculations that belong in the data pipeline.

## Architecture boundary

- The Windows ingestion worker remains responsible for connecting to MetaTrader 5 and extracting market data.
- Storage owns canonical timestamps, instrument identity, candle uniqueness, and data lineage.
- The API exposes read-only, bounded queries over published/validated datasets.
- Lovable consumes the API. It must never connect to the MetaTrader terminal or receive broker credentials.
- The research publication workflow consumes versioned analysis outputs and provenance metadata; it does not publish raw account data.

## API conventions

- Base path: `/v1`.
- JSON responses use UTF-8 and snake_case field names.
- All API timestamps are ISO 8601 UTC with an explicit `Z` or `+00:00` offset.
- Requests containing time bounds must provide timezone-aware timestamps. Naive datetimes are rejected.
- Candle ranges use a half-open interval: `[start, end)`.
- List endpoints are paginated or explicitly capped. The API must never return an unbounded candle history.
- Invalid filters return HTTP 422; unavailable storage returns HTTP 503; unknown resources return HTTP 404.
- Errors use a stable JSON shape: `{"detail":"..."}`. Do not expose SQL, filesystem paths, environment variables, stack traces, or credentials.

## Initial read-only endpoints

### `GET /health/live`

Confirms that the API process is running. It must not expose environment or infrastructure details.

### `GET /health/ready`

Confirms that the configured read store is reachable and that the required schema is available. A failed readiness check returns HTTP 503.

### `GET /v1/market/instruments`

Returns instruments present in the validated market-data store.

Initial fields:
- `symbol`
- `description` when available
- `available_timeframes`
- `first_candle_utc`
- `last_candle_utc`
- `candle_count`

### `GET /v1/market/candles`

Required query parameter:
- `symbol`

Optional query parameters:
- `timeframe` (initially `M1` or `H1`)
- `start` and `end` (timezone-aware ISO 8601)
- `limit` (default 500; maximum 5,000)

Initial candle fields:
- `symbol`, `timeframe`, `timestamp_utc`
- `open`, `high`, `low`, `close`
- `tick_volume`, `spread`, `real_volume`

Responses include `items`, `limit`, and `returned`. Results are ordered by timestamp ascending. The API must not silently shift timestamps to compensate for broker/server clock discrepancies.

## Security and publication rules

- Read-only access only in the initial API release.
- Never expose account IDs, account balances, credentials, terminal paths, or private account metadata.
- CORS origins must be explicitly configured for the deployed Lovable domain; do not use wildcard origins with credentials.
- Secrets belong in deployment secret stores, never in Git or frontend environment variables.
- Public research endpoints may expose only datasets explicitly marked as publishable.
- Market-data freshness and quality status must be visible; stale or rejected data must not be presented as live.

## Versioning and compatibility

- Breaking changes require a new API version path.
- Additive response fields are permitted; existing field meanings and timestamp semantics must remain stable.
- API responses must include enough provenance to identify the source, symbol, timeframe, and observation interval before research publication is enabled.

## Delivery sequence

1. Implement health and read-only market-data endpoints against a local read-only SQLite adapter.
2. Add automated contract tests and CI coverage on Linux and Windows.
3. Introduce a PostgreSQL/Supabase storage adapter and migrations without coupling the API to MT5.
4. Deploy the API with explicit CORS, secrets, health checks, and bounded resource limits.
5. Connect Lovable to the versioned API.
6. Add reproducible research artifacts and a publication workflow after provenance and quality gates are implemented.

## Non-goals for v1

- Broker order execution or trading controls.
- Predictions, buy/sell recommendations, or claims of profitability.
- Unbounded historical exports.
- Direct browser access to SQLite or MetaTrader 5.
