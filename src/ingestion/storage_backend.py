"""Explicit storage-backend selection for ingestion workers.

SQLite remains the default. PostgreSQL is opt-in and requires a DSN.
This module deliberately does not infer credentials or silently fall back.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any


class StorageConfigurationError(ValueError):
    """Raised when the requested persistence backend is not safely configured."""


@dataclass(frozen=True)
class StorageConfig:
    backend: str
    database_url: str | None = None


def load_storage_config(environ: dict[str, str] | None = None) -> StorageConfig:
    """Load explicit backend configuration; absent setting means SQLite."""
    values = os.environ if environ is None else environ
    backend = values.get("GEO_TRADE_STORAGE_BACKEND", "sqlite").strip().lower()
    if backend not in {"sqlite", "postgresql"}:
        raise StorageConfigurationError(
            "GEO_TRADE_STORAGE_BACKEND must be 'sqlite' or 'postgresql'"
        )
    dsn = values.get("GEO_TRADE_DATABASE_URL")
    if backend == "postgresql":
        if not isinstance(dsn, str) or not dsn.strip():
            raise StorageConfigurationError(
                "GEO_TRADE_DATABASE_URL is required when PostgreSQL is selected"
            )
        return StorageConfig(backend="postgresql", database_url=dsn.strip())
    return StorageConfig(backend="sqlite")


def connect_postgres(config: StorageConfig) -> Any:
    """Open a PostgreSQL writer connection only after explicit opt-in."""
    if config.backend != "postgresql" or not config.database_url:
        raise StorageConfigurationError(
            "PostgreSQL connection requires explicit PostgreSQL configuration"
        )
    try:
        import psycopg
    except ImportError as exc:
        raise StorageConfigurationError(
            "Install requirements-api.txt to use the PostgreSQL backend"
        ) from exc
    return psycopg.connect(
        config.database_url,
        connect_timeout=5,
        application_name="GEO_TRADE_ingestion",
    )
