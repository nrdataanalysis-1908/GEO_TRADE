import sqlite3

import pytest
from fastapi.testclient import TestClient

from src.api import storage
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
    monkeypatch.delenv("GEO_TRADE_DATABASE_URL", raising=False)
    monkeypatch.setenv("GEO_TRADE_DB_PATH", str(database))
    with TestClient(app) as test_client:
        yield test_client


def test_liveness_does_not_require_database_configuration(monkeypatch):
    monkeypatch.delenv("GEO_TRADE_DB_PATH", raising=False)
    monkeypatch.delenv("GEO_TRADE_DATABASE_URL", raising=False)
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
    original_connect = storage.sqlite3.connect
    captured = {}

    def track_connection(database, *args, **kwargs):
        captured["database"] = database
        captured["uri"] = kwargs.get("uri")
        return original_connect(database, *args, **kwargs)

    monkeypatch.setattr(storage.sqlite3, "connect", track_connection)
    response = client.get("/v1/market/candles", params={"symbol": "EURUSD"})

    assert response.status_code == 200
    assert captured["uri"] is True
    assert captured["database"].endswith("?mode=ro")


def test_postgres_connection_enforces_read_only_mode(monkeypatch):
    class FakeCursor:
        def __init__(self):
            self.statements = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, statement):
            self.statements.append(statement)

    class FakeConnection:
        def __init__(self):
            self.cursor_instance = FakeCursor()
            self.closed = False

        def cursor(self):
            return self.cursor_instance

        def close(self):
            self.closed = True

    fake_connection = FakeConnection()
    captured = {}

    def fake_connect(database_url, **kwargs):
        captured["database_url"] = database_url
        captured.update(kwargs)
        return fake_connection

    monkeypatch.setenv(
        "GEO_TRADE_DATABASE_URL",
        "postgresql://api_reader:secret@example.invalid:5432/geotrade",
    )
    monkeypatch.setattr(storage.psycopg, "connect", fake_connect)

    with storage.read_connection() as (connection, backend):
        assert connection is fake_connection
        assert backend == "postgresql"

    assert captured["connect_timeout"] == 5
    assert captured["options"] == "-c default_transaction_read_only=on"
    assert fake_connection.cursor_instance.statements == [
        "SET TRANSACTION READ ONLY"
    ]
    assert fake_connection.closed is True


def test_postgres_instrument_query_uses_array_aggregation():
    class FakeConnection:
        def __init__(self):
            self.statement = None

        def execute(self, statement):
            self.statement = statement
            return self

        def fetchall(self):
            return [{
                "symbol": "EURUSD",
                "description": "Euro vs US Dollar",
                "timeframes": ["M1", "H1"],
                "first_candle_utc": None,
                "last_candle_utc": None,
                "candle_count": 0,
            }]

    connection = FakeConnection()
    items = storage.list_instruments(connection, "postgresql")

    assert "ARRAY_AGG(DISTINCT c.timeframe" in connection.statement
    assert items[0]["available_timeframes"] == ["M1", "H1"]


def test_candle_local_timestamp_is_derived_from_authoritative_utc():
    from datetime import datetime, timezone

    class FakeConnection:
        def execute(self, statement, parameters):
            assert "timestamp_brasilia" not in statement
            return self

        def fetchall(self):
            return [{
                "symbol": "EURUSD",
                "timeframe": "M1",
                "timestamp_utc": datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc),
                "open": 1.1,
                "high": 1.2,
                "low": 1.0,
                "close": 1.15,
                "tick_volume": 10,
                "spread": 2,
                "real_volume": 0,
            }]

    items = storage.list_candles(
        FakeConnection(), "postgresql",
        symbol="EURUSD", timeframe="M1", limit=10,
    )
    assert items[0]["timestamp_utc"].isoformat() == "2026-12-15T10:00:00+00:00"
    assert items[0]["timestamp_brasilia"].isoformat() == "2026-12-15T07:00:00-03:00"
