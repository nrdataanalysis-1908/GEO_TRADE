<!-- GEO_TRADE | NR DATA / NR TECH -->
<p align="center">
  <img src="docs/assets/geotrade-hero.svg" alt="GEO_TRADE — Financial Data Engineering" width="100%"/>
</p>

<p align="center">
  <a href="https://pypi.org/project/geotrade/"><img src="https://img.shields.io/pypi/v/geotrade?color=60E6FF&label=PyPI&logo=pypi&logoColor=white" alt="PyPI version"/></a>
  <a href="https://pypi.org/project/geotrade/"><img src="https://img.shields.io/pypi/pyversions/geotrade?color=168AAD&logo=python&logoColor=white" alt="Python versions"/></a>
  <a href="https://github.com/nrdataanalysis-1908/GEO_TRADE/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/nrdataanalysis-1908/GEO_TRADE/tests.yml?branch=main&label=tests&logo=githubactions&logoColor=white" alt="Tests"/></a>
  <a href="https://github.com/nrdataanalysis-1908/GEO_TRADE/actions/workflows/publish.yml"><img src="https://img.shields.io/github/actions/workflow/status/nrdataanalysis-1908/GEO_TRADE/publish.yml?label=PyPI%20publish&logo=githubactions&logoColor=white" alt="PyPI publishing workflow"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-168B70.svg" alt="MIT license"/></a>
</p>

<p align="center">
  <strong>Market-data ingestion · Data quality · Quantitative research · Financial intelligence</strong>
</p>

<p align="center">
  <a href="#-vision">Vision</a> ·
  <a href="#-geotrade-python-package">Python package</a> ·
  <a href="#-platform-architecture">Architecture</a> ·
  <a href="#-quick-start">Quick start</a> ·
  <a href="#-documentation">Documentation</a>
</p>

---

## 🌐 Vision

**GEO_TRADE is a financial data engineering platform designed to transform market data into a reliable foundation for quantitative analysis and market intelligence.**

The platform is broader than its Python package. Its long-term scope encompasses data acquisition, validation, normalization, persistence, processing, quantitative research, analytics, and operational observability.

The engineering principle is straightforward: **reliable decisions require traceable, temporally consistent, and reproducible data.**

## 🧭 GEO_TRADE Python package

The `geotrade` package is one component of the platform. Its specific responsibility is **market-data ingestion for a selected instrument, timeframe, and temporal period**.

Version **0.1.0** is published on PyPI. The initial package exposes the existing MetaTrader 5 ingestion workflows through a unified command-line entry point, while preserving their distinct processing and persistence behavior.

| Workflow | Data granularity | Current responsibility | Output |
|---|---|---|---|
| H1 | 1-hour candles | Historical extraction, OHLC validation, technical feature calculation | CSV |
| M1 | 1-minute candles | Historical extraction, candle validation, instrument metadata | SQLite |

### Install

```bash
python -m pip install geotrade
```

The MetaTrader 5 Python integration is Windows-specific. On Windows, install the desktop terminal and authenticate an account with access to the requested market history.

### Command-line interface

```bash
geotrade --version
geotrade --help
geotrade h1
geotrade m1
```

The commands route to the H1 and M1 ingestion workflows already maintained in the repository. Their native options and extraction behavior remain documented in the respective modules.

### Direct workflow execution

Run from the repository root:

```bash
python -m src.ingestion.market_ingestion
python -m src.ingestion.market_ingestion --date 2026-08-21
python -m src.ingestion.market_ingestion --date 2026-08-21 --symbols EURUSD GBPUSD USDJPY
```

```powershell
python .\src\ingestion\trade2_geo_trade_v2.py
python .\src\ingestion\trade2_geo_trade_v2.py --date 2026-08-21
python .\src\ingestion\trade2_geo_trade_v2.py --symbols EURUSD GBPUSD
python .\src\ingestion\trade2_geo_trade_v2.py --no-open-db
```

The H1 workflow calculates descriptive candle and technical features, including returns, moving averages, RSI, ATR, MACD, and Bollinger Bands. The M1 workflow persists validated raw OHLCV candles and instrument metadata; it does not calculate technical indicators.

> Indicators are descriptive analytical features, not trading recommendations or evidence of predictive performance. Historical extraction depends on the data available from the connected broker and MetaTrader 5 terminal.

## 🏗️ Platform architecture

The platform is organized around distinct engineering responsibilities:

```mermaid
flowchart LR
    A["Market Sources<br/>MetaTrader 5"] --> B["Ingestion<br/>H1 · M1"]
    B --> C["Data Quality<br/>Validation · Deduplication"]
    C --> D["Storage<br/>CSV · SQLite"]
    D --> E["Processing<br/>Features · Normalization"]
    E --> F["Quantitative Research<br/>Backtesting · Evaluation"]
    F --> G["Market Intelligence<br/>Analytics · Monitoring"]
    classDef source fill:#0b2635,stroke:#60E6FF,color:#eafaff
    classDef core fill:#102b35,stroke:#60E6FF,color:#eafaff
    classDef future fill:#10291f,stroke:#36c98b,color:#eafff2
    class A source
    class B,C,D core
    class E,F,G future
```

<p align="center">
  <img src="docs/assets/geo-trade-architecture.svg" alt="GEO_TRADE technical architecture" width="100%"/>
</p>

| Domain | Responsibility | Current maturity |
|---|---|---|
| Market connectivity | MetaTrader 5 terminal and broker-provided history | Implemented |
| Ingestion | H1 and M1 historical extraction | Initial implementation |
| Data quality | OHLC/OHLCV validation, duplicate handling, temporal controls | Implemented in current workflows |
| Persistence | CSV exports and SQLite storage | Implemented |
| Feature engineering | Descriptive technical and candle features for H1 | Initial implementation |
| Quantitative research | Backtesting, model evaluation, and experimentation | Roadmap |
| Intelligence and operations | Analytics interfaces, API, observability, and monitoring | Roadmap |

The architecture diagram and implementation notes are maintained separately from the package installation interface.

## ⚙️ Quick start — development environment

### Requirements

- Python 3.10 or newer.
- Windows for the MetaTrader 5 Python integration.
- MetaTrader 5 desktop terminal installed and authenticated.
- Access to the requested symbols and historical data.
- Dependencies declared in `requirements.txt`.

### Clone and install

```powershell
git clone https://github.com/nrdataanalysis-1908/GEO_TRADE.git
Set-Location .\GEO_TRADE

py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Run tests

```bash
python -m pytest
```

Automated tests cover chronological feature calculation, H1 schema and timestamp validation, duplicate-candle quality controls, M1 OHLCV validation, SQLite idempotency, and Brasília-to-UTC date boundaries. Live extraction still requires validation against an authenticated MetaTrader 5 terminal.

## 🧪 Data engineering principles

- **Temporal integrity:** explicit UTC timestamps and documented Brasília calendar boundaries.
- **Data contracts:** validate schema, numeric values, OHLC relationships, and volume fields before persistence.
- **Deterministic ingestion:** stable keys and idempotent imports for repeated M1 extraction.
- **Reproducibility:** chronological processing, documented transformations, and traceable outputs.
- **Research discipline:** prevent temporal leakage and evaluate strategies with realistic fees, spread, and slippage.
- **Operational safety:** keep credentials, account identifiers, and private market datasets out of version control.

## 🗺️ Development roadmap

- [x] MetaTrader 5 H1 historical ingestion and CSV export.
- [x] H1 OHLC validation and initial technical feature engineering.
- [x] M1 historical ingestion and SQLite persistence.
- [x] Initial package structure, CLI, and PyPI publication pipeline.
- [x] GEO_TRADE 0.1.0 package published to PyPI.
- [ ] Automated integration tests with an active MetaTrader 5 terminal.
- [ ] Structured logs, execution metadata, and ingestion checkpoints.
- [ ] Database migrations, retention policies, and broader storage strategy.
- [ ] API layer and analytics dashboard.
- [ ] Backtesting with fees, spread, slippage, and walk-forward evaluation.
- [ ] Machine-learning experiments with leakage controls, model tracking, and drift monitoring.
- [ ] Platform observability and operational monitoring.

## 📚 Documentation

- [Architecture notes](docs/architecture.md)
- [M1 data contract](docs/m1-data-contract.md)
- [M1 operational runbook](docs/m1-runbook.md)
- [GitHub Actions — tests](.github/workflows/tests.yml)
- [GitHub Actions — PyPI publishing](.github/workflows/publish.yml)
- [PyPI package](https://pypi.org/project/geotrade/)
- [GitHub repository](https://github.com/nrdataanalysis-1908/GEO_TRADE)

## 🔐 Security

Never commit broker credentials, passwords, API keys, `.env` files, terminal data directories, account identifiers, or private raw datasets. Use public sample data in demonstrations.

## ⚖️ Disclaimer

GEO_TRADE is a software engineering and quantitative research project. It does not provide investment advice. The current package focuses on historical market-data ingestion and does not implement broker order execution.
