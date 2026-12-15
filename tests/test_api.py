import sqlite3

import pytest
from fastapi.testclient import TestClient

from src.api import main as api
from src.api.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    database = tmp_path / "market.db"
    connection = sqlite3.connect(database)
    connection.executescript(
        """
        CREATE TABLE ativos (
            id INTEGER PRIMARY KEY,
            symbol TEXT UNIQUE,
            description TEXT
        );
        CREATE TABLE candles (
            id INTEGER PRIMARY KEY,
            timestamp_utc TEXT NOT NULL,
            timestamp_brasilia TEXT NOT NULL,
            symbol TEXT NOT NULL,
            timeframe TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            tick_volume INTEGER,
            spread INTEGER,
            real_volume INTEGER
        );
        INSERT INTO ativos (symbol, description)
        VALUES ('EURUSD', 'Euro vs US Dollar');
        INSERT INTO candles (
            timestamp_utc, timestamp_brasilia, symbol, timeframe,
            open, high, low, close, tick_volume, spread, real_volume
        ) VALUES (
            '2026-12-15T10:00:00+00:00',
            '2026-12-15T07:00:00-03:00',
            'EURUSD', 'M1', 1.1, 1.2, 1.0, 1.15, 100, 2, 0
        );
        """
    )
    connection.commit()
    connection.close()
    monkeypatch.setenv("GEO_TRADE_DB_PATH", str(database))
    with TestClient(app) as test_client:
        yield test_client


def test_liveness_does_not_require_database_configuration(monkeypatch):
    monkeypatch.delenv("GEO_TRADE_DB_PATH", raising=False)
    with TestClient(app) as client:
        response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_readiness_and_instrument_catalog(client):
    assert client.get("/health/ready").json() == {"status": "ready"}
    response = client.get("/v1/market/instruments")
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["symbol"] == "EURUSD"
    assert item["available_timeframes"] == ["M1"]
    assert item["candle_count"] == 1


def test_candle_query_returns_utc_market_data(client):
    response = client.get(
        "/v1/market/candles",
        params={
            "symbol": "EURUSD",
            "timeframe": "M1",
            "start": "2026-12-15T09:00:00Z",
            "end": "2026-12-15T11:00:00Z",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["returned"] == 1
    assert payload["items"][0]["timestamp_utc"] == "2026-12-15T10:00:00+00:00"


@pytest.mark.parametrize(
    "params",
    [
        {"symbol": "../EURUSD"},
        {"symbol": "EURUSD", "limit": 5001},
        {"symbol": "EURUSD", "start": "2026-12-15T10:00:00"},
        {
            "symbol": "EURUSD",
            "start": "2026-12-15T11:00:00Z",
            "end": "2026-12-15T10:00:00Z",
        },
    ],
)
def test_invalid_candle_filters_are_rejected(client, params):
    response = client.get("/v1/market/candles", params=params)
    assert response.status_code == 422


def test_api_uses_read_only_sqlite_connection(client, monkeypatch):
    original_connect = api.sqlite3.connect
    captured = {}

    def track_connection(database, *args, **kwargs):
        captured["database"] = database
        captured["uri"] = kwargs.get("uri")
        return original_connect(database, *args, **kwargs)

    monkeypatch.setattr(api.sqlite3, "connect", track_connection)
    response = client.get("/v1/market/candles", params={"symbol": "EURUSD"})

    assert response.status_code == 200
    assert captured["uri"] is True
    assert captured["database"].endswith("?mode=ro")
