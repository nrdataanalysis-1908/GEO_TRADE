from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest

from src.ingestion.postgres_storage import (
    InvalidMarketData,
    MarketDataConflict,
    normalize_candle,
    upsert_market_data,
)


OBSERVED = datetime(2026, 12, 15, 22, 0, tzinfo=timezone.utc)


def sample_candle(**overrides):
    row = {
        "symbol": "EURUSD",
        "timeframe": "M1",
        "timestamp_utc": datetime(2026, 12, 15, 21, 59, tzinfo=timezone.utc),
        "open": 1.1,
        "high": 1.2,
        "low": 1.0,
        "close": 1.15,
        "tick_volume": 100,
        "spread": 2,
        "real_volume": 0,
        "source": "MetaTrader5",
    }
    row.update(overrides)
    return row


def sample_instrument():
    return {"symbol": "EURUSD", "description": "Euro vs US Dollar"}


def test_normalize_candle_preserves_utc_and_source():
    normalized = normalize_candle(sample_candle(), observed_at=OBSERVED)
    assert normalized[2] == datetime(2026, 12, 15, 21, 59, tzinfo=timezone.utc)
    assert normalized[-1] == "MetaTrader5"


@pytest.mark.parametrize(
    "overrides",
    [
        {"timestamp_utc": datetime(2026, 12, 15, 22, 1, tzinfo=timezone.utc)},
        {"timeframe": "H1"},
        {"high": 1.09},
        {"open": float("nan")},
        {"tick_volume": -1},
        {"spread": 1.5},
    ],
)
def test_normalize_rejects_invalid_or_future_candles(overrides):
    with pytest.raises(InvalidMarketData):
        normalize_candle(sample_candle(**overrides), observed_at=OBSERVED)


def test_future_tolerance_is_explicit_and_does_not_shift_timestamp():
    future = datetime(2026, 12, 15, 22, 0, tzinfo=timezone.utc)
    observed = datetime(2026, 12, 15, 21, 59, 30, tzinfo=timezone.utc)
    candle = sample_candle(timestamp_utc=future)
    normalized = normalize_candle(
        candle, observed_at=observed, future_tolerance=timedelta(seconds=30)
    )
    assert normalized[2] == future


class FakeCursor:
    def __init__(self, *, conflict=False):
        self.rowcount = 1
        self.conflict = conflict
        self.executemany_calls = []
        self.execute_calls = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def executemany(self, statement, parameters):
        self.executemany_calls.append((statement, list(parameters)))
        self.rowcount = 1 if "INSERT INTO public.candles" in statement else len(parameters)

    def execute(self, statement, parameters):
        self.execute_calls.append((statement, list(parameters)))

    def fetchall(self):
        return [("EURUSD", "M1", OBSERVED)] if self.conflict else []


class FakeConnection:
    def __init__(self, *, conflict=False):
        self.fake_cursor = FakeCursor(conflict=conflict)
        self.transactions = 0

    @contextmanager
    def transaction(self):
        self.transactions += 1
        yield

    def cursor(self):
        return self.fake_cursor


def test_writer_uses_one_transaction_and_ignores_exact_replays():
    connection = FakeConnection()
    result = upsert_market_data(
        connection,
        instruments=[sample_instrument()],
        candles=[sample_candle()],
        observed_at=OBSERVED,
    )
    assert connection.transactions == 1
    assert result["instruments_upserted"] == 1
    assert result["candles_received"] == 1
    assert result["candles_inserted"] == 1
    assert result["candles_replayed"] == 0
    assert result["ingestion_run_id"]
    assert any("INSERT INTO public.ingestion_runs" in call[0]
               for call in connection.fake_cursor.execute_calls)
    assert any("UPDATE public.ingestion_runs" in call[0]
               for call in connection.fake_cursor.execute_calls)
    assert len(connection.fake_cursor.executemany_calls) == 2
    assert "ON CONFLICT (symbol, timeframe, timestamp_utc) DO NOTHING" in (
        connection.fake_cursor.executemany_calls[1][0]
    )


def test_writer_aborts_transaction_on_existing_candle_conflict():
    connection = FakeConnection(conflict=True)
    with pytest.raises(MarketDataConflict):
        upsert_market_data(
            connection,
            instruments=[sample_instrument()],
            candles=[sample_candle()],
            observed_at=OBSERVED,
        )


def test_writer_requires_metadata_for_every_candle_symbol():
    with pytest.raises(InvalidMarketData, match="metadata missing"):
        upsert_market_data(
            FakeConnection(),
            instruments=[],
            candles=[sample_candle()],
            observed_at=OBSERVED,
        )


def test_writer_rejects_duplicate_keys_in_same_batch():
    with pytest.raises(InvalidMarketData, match="duplicate"):
        upsert_market_data(
            FakeConnection(),
            instruments=[sample_instrument()],
            candles=[sample_candle(), sample_candle()],
            observed_at=OBSERVED,
        )



@pytest.mark.parametrize(
    "overrides",
    [
        {"source": "x" * 33},
        {"source": "   "},
    ],
)
def test_normalize_rejects_invalid_source_provenance(overrides):
    with pytest.raises(InvalidMarketData, match="source"):
        normalize_candle(sample_candle(**overrides), observed_at=OBSERVED)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"provider": ""},
        {"provider": "p" * 33},
        {"source_server": " "},
        {"source_server": "s" * 129},
    ],
)
def test_writer_rejects_invalid_run_provenance(kwargs):
    with pytest.raises(InvalidMarketData):
        upsert_market_data(
            FakeConnection(),
            instruments=[sample_instrument()],
            candles=[sample_candle()],
            observed_at=OBSERVED,
            **kwargs,
        )
