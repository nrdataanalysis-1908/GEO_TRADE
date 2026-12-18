"""Shared presentation layer for GEO_TRADE command-line workflows."""
from __future__ import annotations

import time
from colorama import Fore, Style

BLUE = Fore.LIGHTBLUE_EX
CYAN = Fore.LIGHTCYAN_EX
GREEN = Fore.LIGHTGREEN_EX
RED = Fore.LIGHTRED_EX
WHITE = Fore.LIGHTWHITE_EX
DIM = Style.DIM
WIDTH = 76


def section(title: str, subtitle: str | None = None) -> None:
    print(BLUE + "═" * WIDTH)
    print(CYAN + f"  {title}")
    if subtitle:
        print(DIM + f"  {subtitle}")
    print(BLUE + "═" * WIDTH)


def instrument(index: int, total: int, symbol: str, timeframe: str,
               date_text: str, candles: int, new_records: int, accumulated: int) -> None:
    print()
    print(CYAN + f"  [{index:05d}/{total:05d}]  {symbol:<18} | {timeframe} | {date_text}")
    print(WHITE + f"    ├─ Candles retrieved : {candles:>10,}")
    print(WHITE + f"    ├─ New records       : {new_records:>10,}")
    print(WHITE + f"    └─ Accumulated       : {accumulated:>10,}")


def progress(index: int, total: int, with_data: int, candles: int,
             new_records: int, errors: int, started_at: float) -> None:
    elapsed = max(time.monotonic() - started_at, 0.001)
    rate = index / elapsed
    remaining = max(total - index, 0)
    eta = remaining / rate if rate > 0 else 0.0
    percent = index / max(total, 1) * 100
    print(BLUE + f"  PROGRESS {index:,}/{total:,} ({percent:5.1f}%)"
          + CYAN + f" | data {with_data:,} | candles {candles:,}"
          + f" | new {new_records:,} | errors {errors:,}"
          + f" | {rate:.1f} inst/s | ETA {eta:.0f}s")


def completed(title: str, rows: list[tuple[str, object]], success: bool) -> None:
    print()
    section(title)
    for label, value in rows:
        print(CYAN + f"  {label:<25}: {value}")
    print((GREEN if success else RED) +
          ("  ✓ PROCESS COMPLETED" if success else "  ! PROCESS COMPLETED WITH ERRORS"))
