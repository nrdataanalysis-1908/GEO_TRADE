"""Resilient MetaTrader 5 session management.

The Python integration communicates with the terminal over IPC. A closed terminal
can invalidate that channel while an ingestion is running; this module centralizes
bounded recovery and never treats a disconnected session as a valid empty result.
"""
from __future__ import annotations

import time
from typing import Callable, TypeVar

T = TypeVar("T")
IPC_ERROR_CODES = {-10004, -10003, -10002}


class MT5ConnectionLost(RuntimeError):
    """Raised when the terminal IPC channel is unavailable."""


def last_error_code(mt5) -> int | None:
    try:
        error = mt5.last_error()
        return int(error[0]) if error else None
    except Exception:
        return None


def is_connection_error(mt5) -> bool:
    if last_error_code(mt5) in IPC_ERROR_CODES:
        return True
    try:
        terminal = mt5.terminal_info()
        return terminal is None or not bool(getattr(terminal, "connected", False))
    except Exception:
        return True


def initialize_session(mt5, terminal_path: str, timeout: int = 120000,
                       attempts: int = 3, retry_delay: float = 2.0) -> bool:
    """Start/reopen the configured terminal and verify both IPC and login state."""
    for attempt in range(1, attempts + 1):
        try:
            mt5.shutdown()
        except Exception:
            pass
        try:
            initialized = mt5.initialize(path=terminal_path, timeout=timeout)
        except Exception:
            initialized = False
        if initialized:
            terminal = mt5.terminal_info()
            account = mt5.account_info()
            if (terminal is not None
                    and bool(getattr(terminal, "connected", False))
                    and account is not None):
                return True
        if attempt < attempts:
            time.sleep(retry_delay * attempt)
    return False


def ensure_session(mt5, terminal_path: str) -> bool:
    """Return immediately for a healthy session; otherwise attempt bounded recovery."""
    try:
        terminal = mt5.terminal_info()
        account = mt5.account_info()
        if (terminal is not None
                and bool(getattr(terminal, "connected", False))
                and account is not None):
            return True
    except Exception:
        pass
    return initialize_session(mt5, terminal_path)


def call_with_reconnect(mt5, terminal_path: str, operation: Callable[[], T],
                        attempts: int = 2) -> T:
    """Retry one instrument operation only after a confirmed IPC/session failure."""
    last_exception = None
    for attempt in range(attempts):
        if not ensure_session(mt5, terminal_path):
            raise MT5ConnectionLost(
                f"Unable to restore MetaTrader 5 session: {mt5.last_error()}"
            )
        try:
            result = operation()
        except Exception as exc:
            if not is_connection_error(mt5):
                raise
            last_exception = exc
            result = None
        else:
            if not is_connection_error(mt5):
                return result
            last_exception = MT5ConnectionLost(
                f"MetaTrader 5 IPC connection lost: {mt5.last_error()}"
            )
        if attempt + 1 < attempts:
            if not initialize_session(mt5, terminal_path):
                break
    raise MT5ConnectionLost(
        f"MetaTrader 5 connection could not be recovered: "
        f"{last_exception or mt5.last_error()}"
    )
