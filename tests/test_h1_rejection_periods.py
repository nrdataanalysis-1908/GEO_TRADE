from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd

import src.ingestion.market_ingestion as h1


class _Terminal:
    def __init__(self, rates):
        self.rates = rates

    def symbol_select(self, symbol, selected):
        return True

    def copy_rates_range(self, *args):
        return self.rates

    def last_error(self):
        return (0, "simulated")


def _bar(timestamp, *, invalid=False):
    return {
        "time": int(timestamp.timestamp()),
        "open": 1.0,
        "high": 0.9 if invalid else 1.2,
        "low": 0.8,
        "close": 1.1,
        "tick_volume": 10,
        "spread": 2,
        "real_volume": 0,
    }


def test_collect_symbol_separates_warmup_and_requested_rejections(monkeypatch):
    start = datetime(2026, 11, 3, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    warmup_start = start - timedelta(hours=h1.WARMUP_HOURS)
    rates = []
    for index in range(30):
        rates.append(_bar(warmup_start + timedelta(hours=index)))
    rates.append(_bar(start - timedelta(hours=1), invalid=True))
    rates.extend(_bar(start + timedelta(hours=index)) for index in range(20))
    rates.append(_bar(start + timedelta(hours=3), invalid=True))
    rates.append({
        **_bar(start + timedelta(hours=4)),
        "time": "not-a-timestamp",
    })

    monkeypatch.setattr(h1, "mt5", _Terminal(rates))

    def fake_features(clean, symbol):
        featured = clean.copy()
        featured["timestamp_utc"] = pd.to_datetime(featured["time"], unit="s", utc=True)
        return featured

    monkeypatch.setattr(h1, "add_features", fake_features)

    frame, rejected, error = h1.collect_symbol("EURUSD", start, end)

    assert error is None
    assert frame is not None
    assert len(frame) == 19
    assert rejected == {
        "rejected_rows": 3,
        "rejected_warmup_rows": 1,
        "rejected_requested_rows": 1,
        "rejected_unclassified_rows": 1,
    }
