from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping
from uuid import uuid4


class MarketDataConflict(ValueError):
    """Raised when an existing candle key contains different market values."""


class InvalidMarketData(ValueError):
    """Raised when a candle or instrument fails canonical validation."""


_CANDLE_FIELDS = (
    "symbol", "timeframe", "timestamp_utc", "open", "high", "low", "close",
    "tick_volume", "spread", "real_volume",
)


def _aware_utc(value: Any, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise InvalidMarketData(f"{field} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _integer(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise InvalidMarketData(f"{field} must be a non-negative integer")
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise InvalidMarketData(f"{field} must be a non-negative integer") from exc
    if not math.isfinite(numeric) or numeric < 0 or not numeric.is_integer():
        raise InvalidMarketData(f"{field} must be a non-negative integer")
    return int(numeric)


def normalize_candle(
    candle: Mapping[str, Any],
    *,
    observed_at: datetime,
    future_tolerance: timedelta = timedelta(0),
) -> tuple[Any, ...]:
    """Validate and normalize one M1/H1 candle without altering its source time."""
    missing = [field for field in _CANDLE_FIELDS if field not in candle]
    if missing:
        raise InvalidMarketData(f"missing candle fields: {', '.join(missing)}")

    symbol = candle["symbol"]
    timeframe = candle["timeframe"]
    if not isinstance(symbol, str) or not symbol or symbol != symbol.strip() or len(symbol) > 32:
        raise InvalidMarketData("symbol must be a trimmed string of 1..32 characters")
    if timeframe not in ("M1", "H1"):
        raise InvalidMarketData("timeframe must be M1 or H1")

    timestamp = _aware_utc(candle["timestamp_utc"], "timestamp_utc")
    if timestamp.second or timestamp.microsecond:
        raise InvalidMarketData("candle timestamp must be minute-aligned")
    if timeframe == "H1" and timestamp.minute:
        raise InvalidMarketData("H1 candle timestamp must be hour-aligned")

    observed = _aware_utc(observed_at, "observed_at")
    if timestamp > observed + future_tolerance:
        raise InvalidMarketData("candle timestamp is ahead of the ingestion clock")

    prices = []
    for field in ("open", "high", "low", "close"):
        try:
            value = float(candle[field])
        except (TypeError, ValueError, OverflowError) as exc:
            raise InvalidMarketData(f"{field} must be a finite positive number") from exc
        if not math.isfinite(value) or value <= 0:
            raise InvalidMarketData(f"{field} must be a finite positive number")
        prices.append(value)
    opening, high, low, close = prices
    if high < max(opening, low, close) or low > min(opening, high, close):
        raise InvalidMarketData("OHLC relationship is invalid")

    source = candle.get("source") or "MetaTrader5"
    if not isinstance(source, str) or not source.strip() or len(source) > 32:
        raise InvalidMarketData("source must be a non-empty string of at most 32 characters")

    return (
        symbol, timeframe, timestamp, opening, high, low, close,
        _integer(candle["tick_volume"], "tick_volume"),
        _integer(candle["spread"], "spread"),
        _integer(candle["real_volume"], "real_volume"),
        source.strip(),
    )


def upsert_market_data(
    connection: Any,
    *,
    instruments: Iterable[Mapping[str, Any]],
    candles: Iterable[Mapping[str, Any]],
    observed_at: datetime,
    future_tolerance: timedelta = timedelta(0),
    provider: str = "MetaTrader5",
    source_server: str | None = None,
) -> dict[str, Any]:
    """Atomically persist instrument metadata and candles in canonical PostgreSQL.

    Existing candle keys are immutable: exact replays are ignored, while any
    OHLCV disagreement aborts the complete transaction.
    """
    if not isinstance(provider, str) or not provider.strip() or len(provider) > 32:
        raise InvalidMarketData("provider must be a non-empty string of at most 32 characters")
    if source_server is not None and (
        not isinstance(source_server, str) or not source_server.strip() or len(source_server) > 128
    ):
        raise InvalidMarketData("source_server must be null or a non-empty string of at most 128 characters")

    normalized = [
        normalize_candle(
            candle, observed_at=observed_at, future_tolerance=future_tolerance
        )
        for candle in candles
    ]
    keys = [(row[0], row[1], row[2]) for row in normalized]
    if len(keys) != len(set(keys)):
        raise InvalidMarketData("input contains duplicate symbol/timeframe/timestamp keys")

    instrument_rows = []
    seen_symbols = set()
    for instrument in instruments:
        symbol = instrument.get("symbol")
        if not isinstance(symbol, str) or not symbol or symbol != symbol.strip() or len(symbol) > 32:
            raise InvalidMarketData("instrument symbol must be a trimmed string of 1..32 characters")
        if symbol in seen_symbols:
            raise InvalidMarketData(f"duplicate instrument metadata: {symbol}")
        seen_symbols.add(symbol)
        instrument_rows.append((
            symbol,
            str(instrument.get("description") or ""),
            str(instrument.get("path") or ""),
            str(instrument.get("currency_base") or ""),
            str(instrument.get("currency_profit") or ""),
            str(instrument.get("currency_margin") or ""),
            instrument.get("digits"),
            instrument.get("point"),
            instrument.get("trade_tick_size"),
            instrument.get("trade_tick_value"),
            instrument.get("volume_min"),
            instrument.get("volume_max"),
            instrument.get("volume_step"),
        ))

    candle_symbols = {row[0] for row in normalized}
    missing_symbols = candle_symbols - seen_symbols
    if missing_symbols:
        raise InvalidMarketData(
            "instrument metadata missing for: " + ", ".join(sorted(missing_symbols))
        )

    run_id = uuid4()
    inserted = 0
    with connection.transaction():
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO public.ingestion_runs (
                    id, provider, source_server, started_at, finished_at,
                    status, symbols_requested, candles_received
                ) VALUES (%s, %s, %s, %s, %s, 'running', %s, %s)
                """,
                (run_id, provider, source_server, _aware_utc(observed_at, "observed_at"),
                 _aware_utc(observed_at, "observed_at"), len(seen_symbols), len(normalized)),
            )
            if instrument_rows:
                cursor.executemany(
                    """
                    INSERT INTO public.ativos (
                        symbol, description, path, currency_base, currency_profit,
                        currency_margin, digits, point, trade_tick_size,
                        trade_tick_value, volume_min, volume_max, volume_step
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (symbol) DO UPDATE SET
                        description = EXCLUDED.description,
                        path = EXCLUDED.path,
                        currency_base = EXCLUDED.currency_base,
                        currency_profit = EXCLUDED.currency_profit,
                        currency_margin = EXCLUDED.currency_margin,
                        digits = EXCLUDED.digits,
                        point = EXCLUDED.point,
                        trade_tick_size = EXCLUDED.trade_tick_size,
                        trade_tick_value = EXCLUDED.trade_tick_value,
                        volume_min = EXCLUDED.volume_min,
                        volume_max = EXCLUDED.volume_max,
                        volume_step = EXCLUDED.volume_step,
                        updated_at = now()
                    """,
                    instrument_rows,
                )

            if normalized:
                cursor.executemany(
                    """
                    INSERT INTO public.candles (
                        symbol, timeframe, timestamp_utc, open, high, low, close,
                        tick_volume, spread, real_volume, source, ingestion_run_id
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (symbol, timeframe, timestamp_utc) DO NOTHING
                    """,
                    [row + (run_id,) for row in normalized],
                )
                inserted = cursor.rowcount

                cursor.execute(
                    """
                    SELECT incoming.symbol, incoming.timeframe, incoming.timestamp_utc
                    FROM (VALUES
                        """
                    + ", ".join(["(%s, %s, %s)"] * len(keys))
                    + """
                    ) AS incoming(symbol, timeframe, timestamp_utc)
                    JOIN public.candles AS stored
                      ON stored.symbol = incoming.symbol
                     AND stored.timeframe = incoming.timeframe
                     AND stored.timestamp_utc = incoming.timestamp_utc
                    JOIN (VALUES
                        """
                    + ", ".join(["(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"] * len(normalized))
                    + """
                    ) AS expected(
                        symbol, timeframe, timestamp_utc, open, high, low, close,
                        tick_volume, spread, real_volume
                    )
                      ON expected.symbol = stored.symbol
                     AND expected.timeframe = stored.timeframe
                     AND expected.timestamp_utc = stored.timestamp_utc
                    WHERE stored.open IS DISTINCT FROM expected.open
                       OR stored.high IS DISTINCT FROM expected.high
                       OR stored.low IS DISTINCT FROM expected.low
                       OR stored.close IS DISTINCT FROM expected.close
                       OR stored.tick_volume IS DISTINCT FROM expected.tick_volume
                       OR stored.spread IS DISTINCT FROM expected.spread
                       OR stored.real_volume IS DISTINCT FROM expected.real_volume
                    """,
                    [value for key in keys for value in key]
                    + [value for row in normalized for value in row[:10]],
                )
                conflicts = cursor.fetchall()
                if conflicts:
                    raise MarketDataConflict(
                        f"{len(conflicts)} existing candle key(s) contain different OHLCV values"
                    )

            cursor.execute(
                """
                UPDATE public.ingestion_runs
                SET finished_at = %s, status = 'succeeded', candles_inserted = %s
                WHERE id = %s
                """,
                (_aware_utc(observed_at, "observed_at"), max(inserted, 0), run_id),
            )

    return {
        "ingestion_run_id": str(run_id),
        "instruments_upserted": len(instrument_rows),
        "candles_received": len(normalized),
        "candles_inserted": max(inserted, 0),
        "candles_replayed": len(normalized) - max(inserted, 0),
    }
