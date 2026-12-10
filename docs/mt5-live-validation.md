# Controlled MetaTrader 5 Live Validation

## Purpose and boundary

This runbook defines a manual smoke test for the H1 and M1 ingestion entry points on Windows with a real, already authenticated MetaTrader 5 desktop terminal.

This is an operator-controlled integration check, not an automated GitHub Actions test. The standard CI matrix uses simulated MT5 behavior and does not establish broker connectivity, account authorization, symbol availability, or historical-data completeness.

The ingestion scripts only request market history and write local CSV/SQLite files. They do not submit, modify, or close trading orders.

## Preconditions

- Windows 10/11 with the MetaTrader 5 desktop terminal installed.
- Terminal opened and authenticated by the operator before running the scripts.
- Python version supported by the project and dependencies installed from `requirements.txt`.
- A symbol name copied exactly from the terminal's Market Watch. Broker suffixes/prefixes may apply.
- A completed historical date with data available for that symbol.
- A dedicated local validation directory with sufficient free space.

Do not send passwords, investor passwords, API keys, account numbers, terminal data folders, or private account screenshots to GitHub, CI logs, or this repository. Do not configure broker credentials as GitHub Actions secrets for this smoke test.

## Prepare the environment

From the repository root in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -c "import MetaTrader5 as mt5; print('MetaTrader5 package:', mt5.__version__)"
```

Confirm the terminal is open and authenticated. Select one liquid symbol actually exposed by the connected broker; replace `EURUSD` below if the broker uses a different exact name.

Choose a completed date. H1 interprets the date as a UTC calendar day. M1 interprets it as a Brasília calendar day. For an uncomplicated smoke test, use a historical weekday for which the broker has both H1 and M1 history.

```powershell
$Symbol = "EURUSD"
$Date = "2026-12-07"
$ValidationRoot = ".\data\live-validation"
New-Item -ItemType Directory -Force -Path $ValidationRoot | Out-Null
```

## H1 live smoke test

```powershell
python -m src.ingestion.market_ingestion --date $Date --symbols $Symbol --output-dir "$ValidationRoot\h1"
$H1ExitCode = $LASTEXITCODE
Write-Host "H1 exit code: $H1ExitCode"
Get-ChildItem "$ValidationRoot\h1"
```

Expected evidence:

- The terminal initializes and reports an authenticated session without printing account details.
- The selected symbol is available and historical H1 bars are returned.
- A CSV and its matching `.manifest.json` are published.
- The manifest's `csv_sha256` matches the CSV file and `rows_exported` is greater than zero.
- `status` is `complete` and the process exit code is zero for a clean run.

A non-zero exit code is a failed/degraded run, even if a CSV exists. Inspect the manifest fields `failed_symbols`, `rejected_rows`, `rejected_warmup_rows`, `rejected_requested_rows`, and `rejected_unclassified_rows`. Do not relabel a degraded run as successful.

## M1 live smoke test

Use a separate SQLite file so this test cannot modify an existing research database:

```powershell
python .\src\ingestion\trade2_geo_trade_v2.py --date $Date --symbols $Symbol --db-path "$ValidationRoot\m1-validation.db" --no-open-db
$M1ExitCode = $LASTEXITCODE
Write-Host "M1 exit code: $M1ExitCode"
```

Expected evidence:

- The terminal initializes and reports an authenticated session without printing account details.
- The selected symbol is found and M1 history is returned for the requested Brasília day.
- The SQLite database is created and the process closes both SQLite and MT5 cleanly.
- The process exit code is zero and the run reports no symbol errors or rejected records.

A zero-row response is not proof of successful ingestion. Check symbol spelling, Market Watch visibility, broker history availability, selected date, and terminal connection before accepting the test.

## SQLite post-run checks

Run these queries using DB Browser for SQLite or another SQLite client against `m1-validation.db`:

```sql
PRAGMA integrity_check;

SELECT
    symbol,
    timeframe,
    COUNT(*) AS candles,
    MIN(timestamp_utc) AS first_utc,
    MAX(timestamp_utc) AS last_utc
FROM candles
GROUP BY symbol, timeframe;

SELECT symbol, timeframe, timestamp_utc, COUNT(*) AS occurrences
FROM candles
GROUP BY symbol, timeframe, timestamp_utc
HAVING COUNT(*) > 1;
```

Acceptance criteria:

- `PRAGMA integrity_check` returns `ok`.
- The duplicate-key query returns no rows.
- The requested symbol/timeframe has records for the requested interval.
- The process exit code is zero.

## Evidence and disposition

Record only non-sensitive evidence:

- UTC timestamp of the test.
- Windows version and Python version.
- MetaTrader5 Python package version and terminal version.
- Symbol and timeframe tested.
- Historical date requested and number of rows returned/exported.
- H1 manifest status and process exit code.
- M1 SQLite integrity result and process exit code.

Do not record account identifiers, balances, credentials, broker login details, or raw terminal data.

The smoke test is accepted only when both H1 and M1 meet their respective criteria. If one workflow fails, report the workflows separately; do not infer that the other passed.

A successful one-symbol smoke test demonstrates only that the selected terminal, account session, symbol, timeframe, date, and broker history worked at that moment. It does not establish production readiness, coverage of all symbols, uninterrupted scheduling, historical completeness, or trading performance.
