# GEO_TRADE Platform API Contract

Status: implemented read-only API boundary; PostgreSQL adapter added  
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
- Authoritative market timestamps are ISO 8601 UTC with an explicit `Z` or `+00:00` offset. The optional `timestamp_brasilia` response field is a derived local-time representation and is never stored as a second authoritative timestamp.
- Requests containing time bounds must provide timezone-aware timestamps. Naive datetimes are rejected.
- Candle ranges use a half-open interval: `[start, end)`.
- List endpoints are explicitly capped. The candle endpoint defaults to 500 rows and has a maximum of 5,000.
- Invalid filters return HTTP 422; unavailable storage returns HTTP 503.
- Errors use a stable JSON shape: `{"detail":"..."}`. Do not expose SQL, filesystem paths, environment variables, stack traces, or credentials.

## Initial read-only endpoints

### `GET /health/live`

Confirms that the API process is running. It does not expose environment or infrastructure details.

### `GET /health/ready`

Confirms that the configured read store is reachable and that the required schema is available. A failed readiness check returns HTTP 503.

### `GET /v1/market/instruments`

Returns instruments represented in the configured market-data store:
- `symbol`
- `description`
- `available_timeframes`
- `first_candle_utc`
- `last_candle_utc`
- `candle_count`

### `GET /v1/market/candles`

Required query parameter:
- `symbol`

Optional query parameters:
- `timeframe` (`M1` or `H1`)
- `start` and `end` (timezone-aware ISO 8601)
- `limit` (default 500; maximum 5,000)

Initial candle fields:
- `symbol`, `timeframe`, `timestamp_utc`, `timestamp_brasilia` (derived using the `America/Sao_Paulo` timezone)
- `open`, `high`, `low`, `close`
- `tick_volume`, `spread`, `real_volume`

Responses include `items`, `limit`, and `returned`. Results are ordered by timestamp ascending. The API must not silently shift timestamps to compensate for broker/server clock discrepancies.

## Storage configuration

The API supports two server-side read adapters:

1. PostgreSQL/Supabase when `GEO_TRADE_DATABASE_URL` is configured.
2. Legacy SQLite when `GEO_TRADE_DATABASE_URL` is absent and `GEO_TRADE_DB_PATH` is configured.

PostgreSQL connections use a five-second connection timeout and enforce read-only transactions. Use a dedicated login role that is a member of `geo_trade_api_reader`; do not use the Supabase `service_role` key or the database owner as the API's normal reader. Store the connection string in the hosting platform's secret manager.

The canonical PostgreSQL schema is defined in `database/migrations/202612150001_market_data.sql`. It includes instrument metadata, ingestion-run provenance, one shared M1/H1 candles table, authoritative UTC timestamps, a unique key on `(symbol, timeframe, timestamp_utc)`, OHLC/volume constraints, query indexes, RLS, and a dedicated read-only database role. Brasília time is derived by the API from UTC; it is not duplicated in the canonical market table. The migration is a reviewed SQL artifact; it has not been applied to a hosted Supabase project.

The market tables are intentionally not exposed to Supabase's Data API. The Lovable frontend must call the GEO_TRADE API, not query these tables directly. Supabase no longer automatically exposes new tables by default, and public Data API access is not required for this architecture.

The PostgreSQL read adapter expects the canonical `public.ativos` and `public.candles` schema. The isolated `src.ingestion.postgres_storage` writer validates UTC alignment, OHLCV values, and future timestamps; writes instrument metadata and candles in one transaction; ignores exact replays; rejects conflicting existing values; and records an ingestion-run provenance row. It is not yet wired into the MT5 M1/H1 workers, and its current automated tests use a fake connection rather than a live PostgreSQL service. Existing SQLite databases remain supported through the legacy API adapter. H1 CSV exports are not yet ingested into PostgreSQL; unified H1/M1 serving depends on worker integration and real PostgreSQL integration testing.

## Security and publication rules

- Read-only access only in the initial API release.
- Never expose account IDs, account balances, credentials, terminal paths, or private account metadata.
- CORS origins must be explicitly configured for the deployed Lovable domain; wildcard origins are rejected.
- Secrets belong in deployment secret stores, never in Git or frontend environment variables.
- Public research endpoints may expose only datasets explicitly marked as publishable.
- Market-data freshness and quality status must be visible; stale or rejected data must not be presented as live.

## Versioning and compatibility

- Breaking changes require a new API version path.
- Additive response fields are permitted; existing field meanings and timestamp semantics must remain stable.
- API responses must include enough provenance to identify the source, symbol, timeframe, and observation interval before research publication is enabled.

## Delivery sequence

1. Implement health and read-only market-data endpoints against local SQLite.
2. Add automated contract tests and CI coverage on Linux and Windows.
3. Add the PostgreSQL/Supabase read adapter and canonical schema.
4. Integrate the isolated PostgreSQL writer into M1/H1 workers and add live PostgreSQL integration tests.
5. Deploy the API with explicit CORS, secrets, health checks, and bounded resource limits.
6. Connect Lovable to the versioned API.
7. Add reproducible research artifacts and a publication workflow after provenance and quality gates are implemented.

## Non-goals for v1

- Broker order execution or trading controls.
- Predictions, buy/sell recommendations, or claims of profitability.
- Unbounded historical exports.
- Direct browser access to SQLite, PostgreSQL, or MetaTrader 5.
