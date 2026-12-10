from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import re
import unicodedata
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

try:
    import MetaTrader5 as mt5
except ImportError:  # MT5 is a Windows terminal integration, not a unit-test dependency.
    mt5 = None

import numpy as np
import pandas as pd
from colorama import Fore, init

init(autoreset=True)
BLUE, CYAN, YELLOW, RED = Fore.LIGHTBLUE_EX, Fore.LIGHTCYAN_EX, Fore.LIGHTYELLOW_EX, Fore.LIGHTRED_EX
TIMEFRAME = getattr(mt5, "TIMEFRAME_H1", None)
TIMEFRAME_NAME = "H1"
# Fourteen calendar days retain enough H1 history across FX weekend closures for EMA(26) warm-up.
WARMUP_HOURS = 14 * 24


class RejectionCounts(int):
    """Integer-compatible rejection total with period-level diagnostics."""

    def __new__(
        cls,
        rejected_warmup_rows=0,
        rejected_requested_rows=0,
        rejected_unclassified_rows=0,
    ):
        total = (
            rejected_warmup_rows
            + rejected_requested_rows
            + rejected_unclassified_rows
        )
        instance = int.__new__(cls, total)
        instance.rejected_warmup_rows = rejected_warmup_rows
        instance.rejected_requested_rows = rejected_requested_rows
        instance.rejected_unclassified_rows = rejected_unclassified_rows
        return instance


ROOT = Path(__file__).resolve().parents[2]


def _has_control_characters(value):
    return any(unicodedata.category(character) in {"Cc", "Cf"} for character in value)


def _has_spreadsheet_formula_prefix(value):
    return value.startswith(("=", "+", "-", "@"))
DEFAULT_TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"


def parse_args():
    parser = argparse.ArgumentParser(description="GEO_TRADE | MT5 H1 market ingestion")
    parser.add_argument("--date", default=datetime.now(timezone.utc).date().isoformat(),
                        help="UTC date YYYY-MM-DD; defaults to current UTC date")
    parser.add_argument("--symbols", nargs="+", help="Optional MT5 symbols; default: all symbols")
    parser.add_argument("--terminal-path", default=DEFAULT_TERMINAL)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data" / "exports")
    return parser.parse_args()


def utc_bounds(day_text):
    if not isinstance(day_text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day_text):
        raise ValueError("date must use YYYY-MM-DD")
    selected = date.fromisoformat(day_text)
    start = datetime.combine(selected, time.min, tzinfo=timezone.utc)
    try:
        end = start + timedelta(days=1)
    except OverflowError as exc:
        raise ValueError("date must allow an exclusive next-day boundary") from exc
    return start, end


def _build_output_path(output_dir, day_text, timestamp=None):
    """Build a collision-resistant H1 export path for one execution."""
    timestamp = timestamp or datetime.now()
    stamp = timestamp.strftime("%Y%m%d_%H%M%S_%f")
    return Path(output_dir) / (
        f"GEO_TRADE_MARKET_H1_DAY_{day_text.replace('-', '')}_{stamp}.csv"
    )


def validate_symbols(symbols):
    """Validate an explicit H1 symbol list without changing its order."""
    if symbols is None:
        return None
    if not isinstance(symbols, (list, tuple)) or not symbols:
        raise ValueError("symbols must be a non-empty list when provided")
    normalized = []
    seen = set()
    for symbol in symbols:
        if (
            not isinstance(symbol, str)
            or not symbol.strip()
            or symbol != symbol.strip()
            or _has_control_characters(symbol)
            or _has_spreadsheet_formula_prefix(symbol)
        ):
            raise ValueError(
                "each symbol must be a non-empty trimmed string without control characters or spreadsheet formula prefixes"
            )
        if symbol in seen:
            raise ValueError(f"duplicate symbol argument: {symbol}")
        seen.add(symbol)
        normalized.append(symbol)
    return normalized


def _parse_integral_timestamp(value):
    """Return exact Unix seconds only when the value is integral and pandas-representable."""
    if isinstance(value, (bool, np.bool_)):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not number.is_finite() or number != number.to_integral_value():
        return None
    try:
        timestamp = int(number)
        converted = pd.to_datetime(timestamp, unit="s", utc=True, errors="coerce")
    except (OverflowError, TypeError, ValueError):
        return None
    return None if pd.isna(converted) else timestamp


def add_features(rates, symbol, timeframe=TIMEFRAME_NAME):
    if not isinstance(rates, pd.DataFrame):
        raise TypeError("rates must be a pandas DataFrame")
    if (
        not isinstance(symbol, str) or not symbol.strip() or symbol != symbol.strip()
        or _has_control_characters(symbol)
        or _has_spreadsheet_formula_prefix(symbol)
    ):
        raise ValueError("symbol must be a non-empty trimmed string without control characters or spreadsheet formula prefixes")
    if (
        not isinstance(timeframe, str) or not timeframe.strip() or timeframe != timeframe.strip()
        or _has_control_characters(timeframe)
        or _has_spreadsheet_formula_prefix(timeframe)
    ):
        raise ValueError("timeframe must be a non-empty trimmed string without control characters or spreadsheet formula prefixes")
    required = ("time", "open", "high", "low", "close")
    missing = [column for column in required if column not in rates.columns]
    if missing:
        raise ValueError(f"Missing required feature columns: {', '.join(missing)}")
    duplicates = rates.columns[rates.columns.duplicated()].tolist()
    if duplicates:
        labels = ", ".join(str(column) for column in duplicates)
        raise ValueError(f"Duplicate feature columns: {labels}")
    if rates.empty:
        raise ValueError("rates must contain at least one market bar")

    df = rates.copy().reset_index(drop=True)
    boolean_rows = df[list(required)].apply(
        lambda column: column.map(
            lambda value: isinstance(value, (bool, np.bool_))
        )
    ).any(axis=1)
    parsed_times = [_parse_integral_timestamp(value) for value in df["time"].tolist()]
    if any(value is None for value in parsed_times):
        raise ValueError("time values must be exact integral Unix seconds within pandas range")
    df["time"] = pd.Series(parsed_times, index=df.index, dtype="int64")
    if any(
        isinstance(value, (complex, np.complexfloating))
        for column in required[1:]
        for value in df[column].tolist()
    ):
        raise ValueError("feature columns must contain real finite numeric values")
    try:
        for column in required[1:]:
            df[column] = pd.to_numeric(df[column], errors="coerce")
        numeric_values = df[list(required)].to_numpy(dtype=float)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError("feature columns must contain finite numeric values") from exc
    if boolean_rows.any() or not np.isfinite(numeric_values).all():
        raise ValueError("feature columns must contain finite numeric values")

    timestamps = pd.to_datetime(df["time"], unit="s", utc=True, errors="coerce")
    if timestamps.isna().any():
        raise ValueError("time values must be representable as UTC timestamps")
    if df["time"].duplicated().any():
        raise ValueError("time values must be unique per symbol and timeframe")

    prices = df[["open", "high", "low", "close"]].to_numpy(dtype=float)
    opening, highest, lowest, closing = prices.T
    if (
        (prices <= 0).any()
        or (highest < np.maximum(opening, closing)).any()
        or (lowest > np.minimum(opening, closing)).any()
        or (highest < lowest).any()
    ):
        raise ValueError("OHLC values must be positive and internally consistent")

    # Rolling indicators must be calculated in chronological order, not merely sorted afterward.
    df = df.sort_values("time", kind="stable").reset_index(drop=True)
    df["timestamp_utc"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df["timestamp_brasilia"] = df["timestamp_utc"].dt.tz_convert("America/Sao_Paulo")
    df["symbol"], df["timeframe"] = symbol, timeframe
    symbol_component = df["symbol"].map(lambda value: f"{len(value)}:{value}")
    timeframe_component = df["timeframe"].map(lambda value: f"{len(value)}:{value}")
    df["candle_id"] = (
        symbol_component + "|" + timeframe_component + "|"
        + df["timestamp_utc"].dt.strftime("%Y%m%d%H%M%S")
    )
    df["range"] = df["high"] - df["low"]
    df["body"] = df["close"] - df["open"]
    df["body_abs"] = df["body"].abs()
    df["upper_wick"] = df["high"] - df[["open", "close"]].max(axis=1)
    df["lower_wick"] = df[["open", "close"]].min(axis=1) - df["low"]
    df["candle_direction"] = np.select(
        [df["close"] > df["open"], df["close"] < df["open"]],
        ["BUY", "SELL"], default="DOJI")
    df["return"] = df["close"].pct_change()
    df["return_pct"] = df["return"] * 100
    for window in (5, 10):
        df[f"sma_{window}"] = df["close"].rolling(window).mean()
        df[f"ema_{window}"] = df["close"].ewm(span=window, adjust=False).mean()
    delta = df["close"].diff()
    gain, loss = delta.clip(lower=0), -delta.clip(upper=0)
    avg_gain, avg_loss = gain.rolling(14).mean(), loss.rolling(14).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["rsi_14"] = 100 - 100 / (1 + rs)
    df.loc[(avg_loss == 0) & (avg_gain > 0), "rsi_14"] = 100
    df.loc[(avg_loss == 0) & (avg_gain == 0), "rsi_14"] = 50
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - df["close"].shift()).abs(),
        (df["low"] - df["close"].shift()).abs()
    ], axis=1).max(axis=1)
    df["atr_14"] = tr.rolling(14).mean()
    ema12 = df["close"].ewm(span=12, adjust=False).mean()
    ema26 = df["close"].ewm(span=26, adjust=False).mean()
    df["macd"] = ema12 - ema26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_histogram"] = df["macd"] - df["macd_signal"]
    middle = df["close"].rolling(20).mean()
    std = df["close"].rolling(20).std()
    df["bollinger_middle"] = middle
    df["bollinger_upper"], df["bollinger_lower"] = middle + 2 * std, middle - 2 * std
    df["volatility_10"] = df["return"].rolling(10).std()
    df["volatility_pct"] = df["volatility_10"] * 100
    for col, value in {
        "hour": df["timestamp_brasilia"].dt.hour,
        "day_of_week": df["timestamp_brasilia"].dt.day_of_week,
        "day_of_month": df["timestamp_brasilia"].dt.day,
        "month": df["timestamp_brasilia"].dt.month,
    }.items():
        df[col] = value

    # Rolling indicators intentionally contain NaN only during their documented
    # warm-up prefixes. Any later NaN, as well as any infinity, signals numeric
    # instability and must not leak into the exported feature set.
    warmup_nan_prefix = {
        "return": 1,
        "return_pct": 1,
        "sma_5": 4,
        "sma_10": 9,
        "rsi_14": 14,
        "atr_14": 13,
        "bollinger_middle": 19,
        "bollinger_upper": 19,
        "bollinger_lower": 19,
        "volatility_10": 10,
        "volatility_pct": 10,
    }
    derived_numeric_columns = (
        "time", "open", "high", "low", "close",
        "range", "body", "body_abs", "upper_wick", "lower_wick",
        "return", "return_pct", "sma_5", "sma_10", "ema_5", "ema_10",
        "rsi_14", "atr_14", "macd", "macd_signal", "macd_histogram",
        "bollinger_middle", "bollinger_upper", "bollinger_lower",
        "volatility_10", "volatility_pct",
    )
    for column in derived_numeric_columns:
        values = df[column].to_numpy(dtype=float)
        allowed_prefix = warmup_nan_prefix.get(column, 0)
        if np.isinf(values).any() or np.isnan(values[allowed_prefix:]).any():
            raise ValueError("feature calculations produced non-finite numeric values")

    return df.sort_values("timestamp_utc").reset_index(drop=True)


def _safe_numeric_value(value):
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return np.nan


_SQLITE_INTEGER_MAX = (1 << 63) - 1


def _parse_nonnegative_int64(value):
    if isinstance(value, (bool, np.bool_)):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if (
        not number.is_finite()
        or number < 0
        or number != number.to_integral_value()
        or number > _SQLITE_INTEGER_MAX
    ):
        return None
    return int(number)


def validate_rates(rates):
    if not isinstance(rates, pd.DataFrame):
        raise TypeError("rates must be a pandas DataFrame")
    required = [
        "time", "open", "high", "low", "close",
        "tick_volume", "spread", "real_volume",
    ]
    missing = sorted(set(required) - set(rates.columns))
    if missing:
        raise ValueError(f"Missing required market columns: {', '.join(missing)}")
    duplicates = set(rates.columns[rates.columns.duplicated()].tolist())
    if duplicates:
        labels = ", ".join(str(label) for label in sorted(duplicates, key=str))
        raise ValueError(f"Duplicate market columns: {labels}")

    clean = rates.copy().reset_index(drop=True)
    boolean_rows = clean[required].apply(
        lambda column: column.map(lambda value: isinstance(value, (bool, np.bool_)))
    ).any(axis=1)
    parsed_times = [_parse_integral_timestamp(value) for value in clean["time"].tolist()]
    clean["time"] = pd.Series(parsed_times, index=clean.index, dtype="object")
    for column in ("open", "high", "low", "close"):
        complex_values = clean[column].map(
            lambda value: isinstance(value, (complex, np.complexfloating))
        )
        if complex_values.any():
            clean.loc[complex_values, column] = np.nan
        try:
            clean[column] = pd.to_numeric(clean[column], errors="coerce")
        except (OverflowError, TypeError, ValueError):
            # One out-of-range Python integer can make pandas abort the entire
            # column conversion. Fall back to row-wise coercion so that only
            # malformed records are rejected instead of the complete batch.
            clean[column] = clean[column].map(_safe_numeric_value)
    for column in ("tick_volume", "spread", "real_volume"):
        parsed_counters = [_parse_nonnegative_int64(value) for value in clean[column].tolist()]
        clean[column] = pd.Series(parsed_counters, index=clean.index, dtype="object")
    clean = clean.dropna(subset=required).copy()
    if clean.empty:
        return clean, len(rates)
    clean["time"] = clean["time"].astype("int64")
    for column in ("tick_volume", "spread", "real_volume"):
        clean[column] = clean[column].astype("int64")

    prices = clean[["open", "high", "low", "close"]].to_numpy(dtype=float)
    valid = ~boolean_rows.loc[clean.index].to_numpy()
    valid &= np.isfinite(prices).all(axis=1)
    valid &= (prices > 0).all(axis=1)
    representable = pd.to_datetime(clean["time"], unit="s", utc=True, errors="coerce")
    valid &= representable.notna().to_numpy()

    valid &= (
        (clean["high"] >= clean[["open", "close", "low"]].max(axis=1)).to_numpy()
        & (clean["low"] <= clean[["open", "close", "high"]].min(axis=1)).to_numpy()
        & (clean["high"] >= clean["low"]).to_numpy()
    )
    clean = clean.loc[valid].copy().sort_values("time", kind="stable")

    # Identical duplicate bars collapse to one row. Conflicting bars for the
    # same timestamp are all rejected instead of selecting an arbitrary price.
    duplicate_rows = clean.loc[clean.duplicated("time", keep=False)]
    indexes_to_drop = []
    market_columns = [column for column in required if column != "time"]
    for _, group in duplicate_rows.groupby("time", sort=False):
        if len(group[market_columns].drop_duplicates()) == 1:
            indexes_to_drop.extend(group.index[1:])
        else:
            indexes_to_drop.extend(group.index)
    if indexes_to_drop:
        clean = clean.drop(index=indexes_to_drop)

    return clean.reset_index(drop=True), len(rates) - len(clean)


def collect_symbol(symbol, start, end):
    validate_symbols([symbol])
    bounds = (start, end)
    if any(
        not isinstance(bound, datetime)
        or bound.tzinfo is None
        or bound.utcoffset() != timedelta(0)
        for bound in bounds
    ):
        raise ValueError("start and end must be UTC-aware datetimes")
    if end <= start:
        raise ValueError("end must be later than start")
    try:
        warmup_start = start - timedelta(hours=WARMUP_HOURS)
    except OverflowError as exc:
        raise ValueError("start is too early for the configured indicator warmup") from exc
    if not mt5.symbol_select(symbol, True):
        return None, 0, f"symbol_select: {mt5.last_error()}"
    rates = mt5.copy_rates_range(symbol, TIMEFRAME, warmup_start, end)
    if rates is None:
        return None, 0, f"copy_rates_range: {mt5.last_error()}"
    if len(rates) == 0:
        return None, 0, None
    raw = pd.DataFrame(rates)
    if raw.columns.duplicated().any() or "time" not in raw.columns:
        clean, rejected = validate_rates(raw)
        rejection_counts = {
            "rejected_warmup_rows": 0,
            "rejected_requested_rows": 0,
            "rejected_unclassified_rows": rejected,
        }
    else:
        parsed_times = [_parse_integral_timestamp(value) for value in raw["time"].tolist()]
        timestamps = [
            pd.Timestamp(value, unit="s", tz="UTC") if value is not None else None
            for value in parsed_times
        ]
        warmup_mask = [
            timestamp is not None
            and pd.Timestamp(warmup_start) <= timestamp < pd.Timestamp(start)
            for timestamp in timestamps
        ]
        requested_mask = [
            timestamp is not None
            and pd.Timestamp(start) <= timestamp < pd.Timestamp(end)
            for timestamp in timestamps
        ]
        unclassified_count = sum(timestamp is None for timestamp in parsed_times)
        warmup_clean, warmup_rejected = validate_rates(raw.loc[warmup_mask].copy())
        requested_clean, requested_rejected = validate_rates(raw.loc[requested_mask].copy())
        clean_frames = [frame for frame in (warmup_clean, requested_clean) if not frame.empty]
        clean = (
            pd.concat(clean_frames, ignore_index=True).sort_values("time", kind="stable")
            if clean_frames else raw.iloc[0:0].copy()
        )
        rejection_counts = {
            "rejected_warmup_rows": warmup_rejected,
            "rejected_requested_rows": requested_rejected,
            "rejected_unclassified_rows": unclassified_count,
        }
    rejected = sum(rejection_counts.values())
    if clean.empty:
        return None, RejectionCounts(**rejection_counts), "All bars failed OHLC validation"
    featured = add_features(clean, symbol)
    mask = (featured["timestamp_utc"] >= pd.Timestamp(start)) & (
        featured["timestamp_utc"] < pd.Timestamp(end))
    result = featured.loc[mask].copy()
    return (
        result if not result.empty else None,
        RejectionCounts(**rejection_counts),
        None,
    )



def _sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json_atomically(payload, destination):
    """Publish strict JSON metadata without replacing a previous file on failure."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(
                payload, stream, ensure_ascii=False, indent=2,
                sort_keys=True, allow_nan=False,
            )
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, destination)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def _write_csv_atomically(frame, destination, columns):
    """Publish a complete CSV or leave the previous destination untouched."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    os.close(descriptor)
    try:
        frame[columns].to_csv(temporary_name, index=False, encoding="utf-8-sig")
        # Windows FlushFileBuffers requires a handle opened with write access.
        with open(temporary_name, "rb+") as stream:
            os.fsync(stream.fileno())
        os.replace(temporary_name, destination)
    except Exception:
        Path(temporary_name).unlink(missing_ok=True)
        raise


def main():
    args = parse_args()
    try:
        args.symbols = validate_symbols(getattr(args, "symbols", None))
    except ValueError as exc:
        print(RED + f"Invalid symbols: {exc}")
        return 2
    print(CYAN + "GEO_TRADE | Desenvolvido por Nadison Roberto | NR TECH | © 2026")
    if mt5 is None:
        print(RED + "MetaTrader5 package is required for live H1 ingestion.")
        return 2
    try:
        start, end = utc_bounds(args.date)
    except ValueError as exc:
        print(RED + f"Invalid date: {exc}")
        return 2
    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(RED + f"Cannot create output directory {args.output_dir}: {exc}")
        return 1
    output = _build_output_path(args.output_dir, args.date)
    connected = False
    shutdown_failed = False
    exit_status = 1
    frames, stats = [], {
        "with_data": 0, "without_data": 0, "errors": 0, "rejected": 0,
        "rejected_warmup": 0, "rejected_requested": 0, "rejected_unclassified": 0,
        "failed_symbols": [],
    }
    try:
        if not mt5.initialize(path=args.terminal_path, timeout=120000):
            raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
        connected = True
        account = mt5.account_info()
        if account is None:
            raise RuntimeError(f"No authenticated MT5 account: {mt5.last_error()}")
        print(CYAN + "Connected | authenticated MT5 session available (account details omitted)")
        if args.symbols:
            symbols = args.symbols
        else:
            found = mt5.symbols_get()
            if found is None:
                raise RuntimeError(f"symbols_get failed: {mt5.last_error()}")
            symbols = []
            seen_symbols = set()
            for item in found:
                symbol = getattr(item, "name", None)
                if isinstance(symbol, str):
                    if symbol in seen_symbols:
                        continue
                    seen_symbols.add(symbol)
                symbols.append(symbol)
        for i, symbol in enumerate(symbols, 1):
            try:
                frame, rejected, error = collect_symbol(symbol, start, end)
                if isinstance(rejected, RejectionCounts):
                    stats["rejected"] += rejected
                    stats["rejected_warmup"] += rejected.rejected_warmup_rows
                    stats["rejected_requested"] += rejected.rejected_requested_rows
                    stats["rejected_unclassified"] += rejected.rejected_unclassified_rows
                else:
                    # Compatibility for callers/tests that provide the legacy integer count.
                    stats["rejected"] += rejected
                    stats["rejected_requested"] += rejected
                if error:
                    stats["errors"] += 1
                    stats["failed_symbols"].append(symbol)
                    print(RED + f"✗ [{i}/{len(symbols)}] {symbol}: {error}")
                elif frame is None:
                    stats["without_data"] += 1
                    print(YELLOW + f"— [{i}/{len(symbols)}] {symbol}: no data")
                else:
                    frames.append(frame)
                    stats["with_data"] += 1
                    print(CYAN + f"✓ [{i}/{len(symbols)}] {symbol}: {len(frame)} candles")
            except Exception as exc:
                stats["errors"] += 1
                stats["failed_symbols"].append(symbol)
                print(RED + f"✗ {symbol}: {exc}")
        if not frames:
            print(RED + "No data collected; CSV not created.")
            return 1
        market = pd.concat(frames, ignore_index=True)
        market = market.drop_duplicates(["symbol", "timeframe", "timestamp_utc"])
        market = market.sort_values(["timestamp_utc", "symbol"]).reset_index(drop=True)
        columns = [
            "candle_id", "timestamp_utc", "timestamp_brasilia", "symbol", "timeframe",
            "open", "high", "low", "close", "tick_volume", "spread", "real_volume",
            "range", "body", "body_abs", "upper_wick", "lower_wick", "candle_direction",
            "return", "return_pct", "sma_5", "sma_10", "ema_5", "ema_10", "rsi_14",
            "atr_14", "macd", "macd_signal", "macd_histogram", "bollinger_upper",
            "bollinger_middle", "bollinger_lower", "volatility_10", "volatility_pct",
            "hour", "day_of_week", "day_of_month", "month"]
        _write_csv_atomically(market, output, columns)
        manifest = {
            "schema_version": 1,
            "status": (
                "partial" if stats["errors"]
                else "degraded" if stats["rejected"]
                else "complete"
            ),
            "timeframe": TIMEFRAME_NAME,
            "date_utc": args.date,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "csv_file": output.name,
            "csv_sha256": _sha256_file(output),
            "rows_exported": int(len(market)),
            "symbols_requested": len(symbols),
            "symbols_with_data": stats["with_data"],
            "symbols_without_data": stats["without_data"],
            "symbols_with_errors": stats["errors"],
            "failed_symbols": stats["failed_symbols"],
            "rejected_rows": stats["rejected"],
            "rejected_warmup_rows": stats["rejected_warmup"],
            "rejected_requested_rows": stats["rejected_requested"],
            "rejected_unclassified_rows": stats["rejected_unclassified"],
        }
        try:
            _write_json_atomically(manifest, output.with_suffix(".manifest.json"))
        except Exception:
            # A CSV without its integrity manifest is not a published H1 run.
            output.unlink(missing_ok=True)
            raise
        print(CYAN + f"Exported {len(market)} candles to {output}")
        print(CYAN + f"Symbols with data={stats['with_data']} | without={stats['without_data']} "
                     f"| errors={stats['errors']} | rejected rows={stats['rejected']}")
        # Degraded data quality is an operational failure for unattended runs.
        exit_status = 1 if stats["errors"] or stats["rejected"] else 0
    except Exception as exc:
        print(RED + f"FATAL: {exc}")
        return 1
    finally:
        if connected:
            try:
                mt5.shutdown()
                print(CYAN + "MT5 connection closed.")
            except Exception as exc:
                shutdown_failed = True
                print(YELLOW + f"MT5 shutdown failed: {exc}")

    return 1 if exit_status or shutdown_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
