from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from src.ingestion import trade2_geo_trade_v2 as m1


UTC = timezone.utc
START = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
END = START + timedelta(days=1)


def instrument():
    return SimpleNamespace(
        name="EURUSD",
        description="Euro vs US Dollar",
        path="Forex\\Majors",
        currency_base="EUR",
        currency_profit="USD",
        currency_margin="EUR",
        digits=5,
        point=0.00001,
        trade_tick_size=0.00001,
        trade_tick_value=1.0,
        volume_min=0.01,
        volume_max=100.0,
        volume_step=0.01,
    )


def rate(epoch, **overrides):
    row = {
        "time": epoch,
        "open": 1.1,
        "high": 1.2,
        "low": 1.0,
        "close": 1.15,
        "tick_volume": 100,
        "spread": 10,
        "real_volume": 0,
    }
    row.update(overrides)
    return row


def test_m1_postgres_adapter_maps_valid_rates_and_instrument(monkeypatch):
    observed = {}
    def fake_upsert(connection, **kwargs):
        observed["connection"] = connection
        observed.update(kwargs)
        return {
            "ingestion_run_id": "run-123",
            "candles_inserted": len(kwargs["candles"]),
        }

    monkeypatch.setattr(
        "src.ingestion.postgres_storage.upsert_market_data", fake_upsert
    )
    connection = object()
    epoch = int(datetime(2026, 12, 14, 12, 30, tzinfo=UTC).timestamp())

    result = m1.persistir_m1_postgres(
        connection, instrument(), [rate(epoch)], START, END
    )

    assert observed["connection"] is connection
    assert observed["instruments"][0]["symbol"] == "EURUSD"
    assert observed["candles"][0]["timeframe"] == "M1"
    assert observed["candles"][0]["timestamp_utc"] == datetime.fromtimestamp(epoch, UTC)
    assert result["ingestion_run_id"] == "run-123"
    assert result["encontrados"] == 1
    assert result["inseridos"] == 1
    assert result["rejeitados"] == 0


def test_m1_postgres_adapter_rejects_invalid_rate_before_writer(monkeypatch):
    epoch = int(datetime(2026, 12, 14, 12, 30, tzinfo=UTC).timestamp())
    invalid = rate(epoch, high=0.9)

    # The writer is still called for provenance even if all rows are rejected;
    # the fake returns an empty successful ingestion run.
    captured = {}
    def capture(connection, **kwargs):
        captured.update(kwargs)
        return {"ingestion_run_id": "empty-run", "candles_inserted": 0}
    monkeypatch.setattr(
        "src.ingestion.postgres_storage.upsert_market_data", capture
    )
    result = m1.persistir_m1_postgres(
        object(), instrument(), [invalid], START, END
    )
    assert captured["candles"] == []
    assert result["rejeitados"] == 1
    assert result["encontrados"] == 0


def test_m1_postgres_adapter_keeps_only_requested_utc_interval(monkeypatch):
    captured = {}
    def capture(connection, **kwargs):
        captured.update(kwargs)
        return {"ingestion_run_id": "range-run", "candles_inserted": len(kwargs["candles"])}
    monkeypatch.setattr(
        "src.ingestion.postgres_storage.upsert_market_data", capture
    )
    before = int(datetime(2026, 12, 13, 23, 59, tzinfo=UTC).timestamp())
    inside = int(datetime(2026, 12, 14, 0, 0, tzinfo=UTC).timestamp())
    after = int(datetime(2026, 12, 15, 0, 0, tzinfo=UTC).timestamp())

    result = m1.persistir_m1_postgres(
        object(), instrument(), [rate(before), rate(inside), rate(after)], START, END
    )
    assert len(captured["candles"]) == 1
    assert captured["candles"][0]["timestamp_utc"] == START
    assert result["encontrados"] == 1



def test_m1_postgres_adapter_collapses_identical_duplicates(monkeypatch):
    captured = {}
    def capture(connection, **kwargs):
        captured.update(kwargs)
        return {"ingestion_run_id": "duplicate-run", "candles_inserted": 1}
    monkeypatch.setattr(
        "src.ingestion.postgres_storage.upsert_market_data", capture
    )
    epoch = int(datetime(2026, 12, 14, 12, 30, tzinfo=UTC).timestamp())
    row = rate(epoch)

    result = m1.persistir_m1_postgres(
        object(), instrument(), [row, dict(row)], START, END
    )
    assert len(captured["candles"]) == 1
    assert result["rejeitados"] == 1
    assert result["encontrados"] == 1


def test_m1_postgres_adapter_rejects_conflicting_duplicate_group(monkeypatch):
    captured = {}
    def capture(connection, **kwargs):
        captured.update(kwargs)
        return {"ingestion_run_id": "conflict-run", "candles_inserted": 0}
    monkeypatch.setattr(
        "src.ingestion.postgres_storage.upsert_market_data", capture
    )
    epoch = int(datetime(2026, 12, 14, 12, 30, tzinfo=UTC).timestamp())
    first = rate(epoch)
    second = rate(epoch, close=1.16)

    result = m1.persistir_m1_postgres(
        object(), instrument(), [first, second], START, END
    )
    assert captured["candles"] == []
    assert result["rejeitados"] == 2
    assert result["encontrados"] == 0



def test_m1_postgres_adapter_records_empty_poll(monkeypatch):
    captured = {}

    def capture(connection, **kwargs):
        captured.update(kwargs)
        return {"ingestion_run_id": "zero-candle-run", "candles_inserted": 0}

    monkeypatch.setattr(
        "src.ingestion.postgres_storage.upsert_market_data", capture
    )
    result = m1.persistir_m1_postgres(
        object(), instrument(), [], START, END
    )

    assert captured["candles"] == []
    assert captured["instruments"][0]["symbol"] == "EURUSD"
    assert result["ingestion_run_id"] == "zero-candle-run"
    assert result["encontrados"] == 0
    assert result["inseridos"] == 0
