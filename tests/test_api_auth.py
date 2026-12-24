import pytest
from fastapi import HTTPException

from src.api import app as api_app
from src.api.app import _require_api_key


@pytest.fixture(autouse=True)
def clear_rate_limit_state():
    with api_app._RATE_LIMIT_LOCK:
        api_app._RATE_LIMIT_BUCKETS.clear()
    yield
    with api_app._RATE_LIMIT_LOCK:
        api_app._RATE_LIMIT_BUCKETS.clear()


def test_api_key_fails_closed_when_server_secret_is_missing(monkeypatch):
    monkeypatch.delenv("GEO_TRADE_API_KEY", raising=False)

    with pytest.raises(HTTPException) as exc:
        _require_api_key()

    assert exc.value.status_code == 503


@pytest.mark.parametrize("provided", [None, "", "wrong-key"])
def test_api_key_rejects_missing_or_invalid_credentials(monkeypatch, provided):
    monkeypatch.setenv("GEO_TRADE_API_KEY", "s" * 48)

    with pytest.raises(HTTPException) as exc:
        _require_api_key(provided)

    assert exc.value.status_code == 401


def test_api_key_accepts_matching_credential(monkeypatch):
    secret = "s" * 48
    monkeypatch.setenv("GEO_TRADE_API_KEY", secret)

    assert _require_api_key(secret) is None


def test_api_key_rejects_server_secret_shorter_than_32_chars(monkeypatch):
    monkeypatch.setenv("GEO_TRADE_API_KEY", "too-short")

    with pytest.raises(HTTPException) as exc:
        _require_api_key("too-short")

    assert exc.value.status_code == 503


def test_api_key_rate_limit_returns_429_and_retry_after(monkeypatch):
    secret = "s" * 48
    monkeypatch.setenv("GEO_TRADE_API_KEY", secret)
    monkeypatch.setattr(api_app, "_RATE_LIMIT_REQUESTS", 2)

    assert _require_api_key(secret) is None
    assert _require_api_key(secret) is None

    with pytest.raises(HTTPException) as exc:
        _require_api_key(secret)

    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"].isdigit()
