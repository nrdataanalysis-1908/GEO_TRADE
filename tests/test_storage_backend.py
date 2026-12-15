import pytest

from src.ingestion.storage_backend import (
    StorageConfigurationError,
    StorageConfig,
    load_storage_config,
)


def test_storage_backend_defaults_to_sqlite_without_database_url():
    config = load_storage_config({})
    assert config == StorageConfig(backend="sqlite", database_url=None)


def test_postgresql_requires_explicit_backend_and_dsn():
    with pytest.raises(StorageConfigurationError, match="DATABASE_URL is required"):
        load_storage_config({"GEO_TRADE_STORAGE_BACKEND": "postgresql"})


def test_postgresql_configuration_is_explicit_and_normalized():
    config = load_storage_config({
        "GEO_TRADE_STORAGE_BACKEND": " PostgreSQL ",
        "GEO_TRADE_DATABASE_URL": " postgres://user:secret@localhost/db ",
    })
    assert config.backend == "postgresql"
    assert config.database_url == "postgres://user:secret@localhost/db"


def test_unknown_backend_is_rejected_instead_of_falling_back():
    with pytest.raises(StorageConfigurationError, match="must be"):
        load_storage_config({"GEO_TRADE_STORAGE_BACKEND": "auto"})
