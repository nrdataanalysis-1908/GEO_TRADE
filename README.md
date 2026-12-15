# GEO_TRADE

<p align="center">
  <strong>Financial Data Engineering · Quantitative Research</strong><br/>
  A modular foundation for reliable market-data ingestion, reproducible research, and systematic strategy validation.
</p>

<p align="center">
  <img src="docs/assets/geo-trade-architecture.svg" alt="GEO_TRADE platform architecture" width="100%"/>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white"/>
  <img alt="MetaTrader 5" src="https://img.shields.io/badge/Source-MetaTrader%205-2B579A"/>
  <img alt="Data" src="https://img.shields.io/badge/Data-OHLCV%20%7C%20H1%20%7C%20M1-00A6A6"/>
  <img alt="Storage" src="https://img.shields.io/badge/Storage-CSV%20%7C%20SQLite-168B70"/>
  <img alt="License" src="https://img.shields.io/badge/License-MIT-64748b"/>
</p>

## Overview

GEO_TRADE is an evolving engineering project focused on market-data ingestion, data quality, feature engineering, and quantitative research. The repository currently contains two independent ingestion workflows from MetaTrader 5:

- **H1 feature workflow:** collects hourly candles, validates OHLC records, calculates descriptive technical features, and exports datasets as CSV.
- **M1 historical workflow:** collects one-minute candles for a Brasília calendar day, converts the requested interval to UTC, and persists candles and instrument metadata in SQLite.

The workflows address different research needs and have independent entry points and output formats.

> Scope transparency: MT5 ingestion, H1 feature calculation, CSV export, M1 persistence in SQLite, and a read-only FastAPI service with SQLite and PostgreSQL adapters are implemented. The canonical Supabase/PostgreSQL schema is defined but has not been applied to a hosted project. A first transactional PostgreSQL writer with UTC/future-time validation, immutable candle keys, and ingestion-run provenance is implemented as an isolated adapter. Explicit backend configuration (SQLite by default; PostgreSQL only when deliberately selected with a DSN) is now available as a separate foundation module. The M1 worker now supports explicit opt-in PostgreSQL persistence through the canonical writer; SQLite remains the default. H1 still exports CSV and is not yet wired to PostgreSQL. Real PostgreSQL integration tests, unified serving, dashboards, strategy backtesting, machine learning, and broker order execution remain on the development roadmap.

## Platform architecture

| Layer | Responsibility | Status |
|---|---|---|
| Market data | MetaTrader 5 terminal | Implemented |
| Ingestion and quality | H1/M1 extraction, OHLC validation, deduplication, and H1 feature engineering | Initial implementation |
| Storage and consumption | CSV exports, SQLite persistence, PostgreSQL read adapter/writer, canonical relational schema | Initial implementation; hosted DB not provisioned |
| Quantitative research and operations | Read-only API foundation; backtesting, model validation, dashboard, and observability | Initial API implementation |

See the [architecture notes](docs/architecture.md), [platform API contract](docs/platform-api-contract.md), [research publication contract](docs/research-publication-contract.md), and the [SVG diagram](docs/assets/geo-trade-architecture.svg).

## Repository structure

```text
GEO_TRADE/
├── data/
│   └── exports/                       # Generated files (ignored by Git)
├── docs/
│   ├── architecture.md
│   ├── platform-api-contract.md
│   ├── research-publication-contract.md
│   └── assets/
│       └── geo-trade-architecture.svg
├── src/
│   ├── api/
│   │   └── main.py                   # Read-only FastAPI endpoints
│   └── ingestion/
│       ├── postgres_storage.py       # Transactional PostgreSQL writer adapter
│       ├── storage_backend.py        # Explicit SQLite/PostgreSQL configuration
│       ├── market_ingestion.py        # H1 -> features -> CSV
│       └── trade2_geo_trade_v2.py     # M1 -> SQLite
├── tests/
│   └── ...                         # H1/M1 regression and data-quality tests
├── .env.example
├── .gitignore
├── requirements.txt
├── requirements-api.txt
└── README.md
```

## Read-only API foundation

The API is a read-only adapter over SQLite or PostgreSQL/Supabase. It does not connect to MetaTrader 5, execute orders, or expose account metadata.

Install the API runtime dependencies and configure the path to an existing market database:

```powershell
python -m pip install -r requirements-api.txt
$env:GEO_TRADE_DB_PATH = "C:\path\to\geo_trade_completo.db"
$env:GEO_TRADE_CORS_ORIGINS = "https://your-lovable-domain.example"
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Initial endpoints:

- `GET /health/live` — process liveness.
- `GET /health/ready` — read-store and schema readiness.
- `GET /v1/market/instruments` — instruments represented in the SQLite candle store.
- `GET /v1/market/candles?symbol=EURUSD&timeframe=M1&limit=500` — bounded candle query; optional timezone-aware `start` and `end` use UTC half-open intervals.

Both adapters enforce read-only access; PostgreSQL uses a dedicated reader role and read-only transactions. Candle responses are capped at 5,000 rows and naive timestamps are rejected. The PostgreSQL adapter expects the schema in `database/migrations/202612150001_market_data.sql`; this migration has not been applied to a hosted project. The current ingestion scripts still write to CSV/SQLite, so PostgreSQL ingestion and unified H1/M1 publication are not yet implemented. Configure explicit CORS origins and never expose a local development server directly to the public internet.

## Ingestion storage selection (foundation)

The storage selector preserves SQLite as the default and refuses implicit backend switching. The M1 worker consumes this setting; the H1 worker does not yet:

```powershell
# Default behavior: existing SQLite workflow
# PostgreSQL is selected only when both variables are deliberately set
$env:GEO_TRADE_STORAGE_BACKEND = "postgresql"
$env:GEO_TRADE_DATABASE_URL = "postgresql://..."
```

`load_storage_config()` validates the selection and `connect_postgres()` opens a writer connection only for an explicit PostgreSQL configuration. Do not put a DSN in source control or share it in chat. For M1, set both variables before running the existing worker command; the worker then persists each symbol as a transaction through the canonical writer. If either variable is absent, M1 retains its original SQLite behavior. H1 remains CSV-only pending its own adapter and validation.

## H1 workflow: features and CSV

The H1 entry point is `src.ingestion.market_ingestion`.

1. Initializes the local MetaTrader 5 terminal and checks account availability.
2. Resolves the requested symbols or lists the symbols available in the terminal.
3. Retrieves H1 candles with an additional historical warm-up window for calculations.
4. Validates required columns, finite and representable timestamps, non-Boolean market values, and OHLC consistency; removes identical duplicate candles and rejects conflicting candles at the same timestamp.
5. Sorts candles chronologically before calculating candle anatomy, returns, moving averages, RSI, ATR, MACD, Bollinger Bands, and time-based features.
6. Filters records for the requested UTC day.
7. Removes duplicates by symbol, timeframe, and timestamp, then exports a consolidated CSV.

Examples:

```powershell
python -m src.ingestion.market_ingestion
python -m src.ingestion.market_ingestion --date 2026-08-21
python -m src.ingestion.market_ingestion --date 2026-08-21 --symbols EURUSD GBPUSD USDJPY
```

Indicators are descriptive features, not trading signals or evidence of predictive performance. The latest H1 candle may still be forming.

## M1 workflow: historical candles and SQLite/PostgreSQL

The M1 entry point is `src/ingestion/trade2_geo_trade_v2.py`. It stores raw one-minute candle fields in OHLCV format and instrument metadata; it does not calculate technical indicators. SQLite remains the default. PostgreSQL is selected only when `GEO_TRADE_STORAGE_BACKEND=postgresql` and `GEO_TRADE_DATABASE_URL` are both explicitly configured. The PostgreSQL path applies the same candle validation, preserves source timestamps without clock shifting, and delegates atomic persistence and immutable-key conflict checks to the canonical writer.

Key behaviors:

- Interprets `--date` as a Brasília calendar date (UTC−03:00); by default, it processes the previous Brasília day.
- Converts local-day boundaries to UTC and applies a half-open interval: `[start, end)`.
- Stores timestamps in UTC and Brasília time for each candle.
- Validates each M1 candle before persistence: finite and positive prices, consistent OHLC bounds, and non-negative integer volume/spread fields; Boolean values and invalid records are rejected before writing to SQLite.
- Uses a unique key on `(symbol, timeframe, timestamp_utc)`; SQLite uses `INSERT OR IGNORE`, while PostgreSQL uses transactional upsert with exact replay detection and rejects conflicting OHLCV values.
- Updates instrument metadata without replacing the main record.
- Reports processed instruments, candles found and inserted, rejected-record counts, errors, and database totals. Individual rejected records are not yet persisted to a separate quarantine or audit file.
- Can optionally open DB Browser for SQLite after execution when SQLite is selected. PostgreSQL runs do not create or open a local SQLite database.

Examples (PowerShell):

```powershell
python .\src\ingestion\trade2_geo_trade_v2.py
python .\src\ingestion\trade2_geo_trade_v2.py --date 2026-08-21
python .\src\ingestion\trade2_geo_trade_v2.py --symbols EURUSD GBPUSD
python .\src\ingestion\trade2_geo_trade_v2.py --no-open-db
```

Optional arguments:

- `--date YYYY-MM-DD`: Brasília calendar date to extract.
- `--symbols`: one or more MT5 instrument symbols; without this argument, the script lists the terminal's symbols.
- `--terminal-path`: path to `terminal64.exe`.
- `--db-path`: SQLite database destination (default: `~/Downloads/geo_trade_completo.db`).
- `--no-open-db`: skips the optional DB Browser launch.

The M1 script requires the Python packages `MetaTrader5` and `colorama`. The terminal must be installed, running or available for launch at the configured path, and authenticated with access to the requested market history.

## Requirements

- Windows with the MetaTrader 5 desktop terminal installed.
- A valid account authenticated in the terminal.
- Python 3.10 or newer.
- Dependencies listed in `requirements.txt`.

## Setup (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If script activation is restricted, invoke the virtual environment's interpreter directly.

## Tests

```powershell
python -m pytest
```

Automated tests cover chronological feature calculation, H1 schema/timestamp/duplicate quality controls, M1 OHLCV type and value validation, SQLite idempotency, M1-to-PostgreSQL payload mapping and UTC filtering, backend configuration, date boundaries between Brasília and UTC, and the read-only API contract. The PostgreSQL writer is covered by unit tests with a fake connection; a real PostgreSQL service integration test remains outstanding. Real-environment M1 extraction still depends on a locally authenticated MT5 terminal and must be tested in that environment.

## Live MetaTrader 5 validation

For a controlled Windows smoke test using an already authenticated desktop terminal, follow the [MT5 live validation runbook](docs/mt5-live-validation.md). The procedure uses one explicitly selected symbol and a dedicated output directory/database; it does not place orders or require credentials in CI.

## Engineering principles

- Explicit UTC timestamps and documented time-zone conversion.
- Additional historical warm-up data before calculating rolling indicators.
- Temporal discipline and chronological validation for future machine-learning work.
- Data-quality checks, deterministic identifiers, and reproducible exports.
- Idempotent persistence for repeated M1 imports.
- Credentials and generated market data excluded from version control.
- No profitability claims without out-of-sample evidence and realistic costs.

## Development roadmap

- [x] Initial MT5 H1 ingestion and CSV export.
- [x] OHLC validation and initial technical feature implementation.
- [x] M1 historical ingestion and SQLite persistence.
- [x] Repository documentation and architecture diagram.
- [ ] Automated integration test with an active MT5 terminal.
- [ ] Structured logging, execution metadata, and ingestion checkpoints.
- [ ] Database migrations and retention strategy.
- [x] Initial read-only API over the M1 SQLite store.
- [x] Initial PostgreSQL/Supabase read adapter and canonical schema artifact.\n- [ ] Provision hosted Supabase database and validate the migration.\n- [ ] PostgreSQL ingestion writer, H1/M1 unification, and ingestion lineage.
- [ ] Lovable analytics dashboard and public research publication workflow.
- [ ] Backtesting with fees, spread, slippage, and walk-forward evaluation.
- [ ] Machine-learning experiments with leakage controls, model tracking, and drift monitoring.

## Security

Never commit broker credentials, passwords, API keys, `.env` files, terminal data directories, account identifiers, or private raw datasets. Use public sample data in demonstrations.

## Disclaimer

GEO_TRADE is a software engineering and quantitative research project. It does not provide investment advice and currently does not implement real-time order execution.
