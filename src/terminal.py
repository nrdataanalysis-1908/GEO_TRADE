"""Interactive GEO_TRADE terminal experience."""

from __future__ import annotations

import json
import os
import platform
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from colorama import Fore, Style, init

init(autoreset=True)

C = Fore.LIGHTCYAN_EX
B = Fore.LIGHTBLUE_EX
G = Fore.LIGHTGREEN_EX
Y = Fore.LIGHTCYAN_EX
R = Fore.LIGHTRED_EX
W = Fore.LIGHTWHITE_EX
DIM = Style.DIM

GITHUB = "https://github.com/nrdataanalysis-1908/GEO_TRADE"
HISTORY_FILE = Path.home() / ".geotrade" / "terminal_history.json"
DEFAULT_TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"


def _clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def _line(char: str = "─", width: int = 76) -> str:
    return char * width


def _logo() -> None:
    globe = [
        "             .-─────────-.",
        "          .-'  ╱  │  ╲    '-.",
        "        .'   ╱    │    ╲      '.",
        "       /  ──┼─────┼─────┼──      \\",
        "      |      ╲    │    ╱          |",
        "      |   ────╲───●───╱────        |",
        "       \\       ╲  │  ╱            /",
        "        '.       ╲│╱            .'",
        "          '-._______________.-'",
    ]
    print(C + "\n".join(globe))
    print()
    print(C + "  MARKET INTELLIGENCE")
    print(W + "  GEO_TRADE")
    print(DIM + "  FINANCIAL DATA & QUANTITATIVE ANALYTICS")
    print(DIM + "  DEVELOPED BY NADISON ROBERTO")
    print(DIM + "  NR TECH © 2026")
    print(DIM + f"  {GITHUB}")


def _header(section: str = "COMMAND CENTER") -> None:
    _clear()
    _logo()
    print(B + _line("═"))
    print(C + f"  {section}")
    print(B + _line("═"))


def _pause() -> None:
    input(W + "\n  Press ENTER to return to the menu...")


def _history_read() -> list[dict]:
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _history_write(entry: dict) -> None:
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    entries = _history_read()
    entries.append(entry)
    HISTORY_FILE.write_text(
        json.dumps(entries[-100:], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _default_date() -> date:
    brasilia = timezone(timedelta(hours=-3))
    return datetime.now(brasilia).date() - timedelta(days=1)


def _valid_date(value: str) -> date:
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError
    return parsed


def _run_workflow(label: str, module: str, selected_date: str, extra: tuple[str, ...] = ()) -> int:
    import importlib

    workflow = importlib.import_module(module)
    original_argv = sys.argv[:]
    try:
        sys.argv = [f"geotrade {label.lower()}", "--date", selected_date, *extra]
        result = workflow.main()
        return 0 if result is None else int(result)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(R + f"\n  Falha em {label}: {exc}")
        return 1
    finally:
        sys.argv = original_argv


def _ingestion() -> None:
    _header("GLOBAL HISTORICAL INGESTION")
    default = _default_date()
    print(W + "  Single operational input: extraction date.")
    print(DIM + "  Press ENTER to use D-1 (the previous calendar day in Brasilia).")
    print(Y + "  The instrument universe is retrieved directly from MetaTrader 5.")
    print()
    raw = input(C + f"  Data [YYYY-MM-DD] [{default.isoformat()}]: " + W).strip()
    if not raw:
        selected = default.isoformat()
    else:
        try:
            selected = _valid_date(raw).isoformat()
        except ValueError:
            print(R + "\n  Invalid date. Use YYYY-MM-DD.")
            _pause()
            return

    print()
    print(B + _line())
    print(C + f"  SELECTED DATE: {selected}")
    print(W + "  H1: one-hour candles; calendar-day window in UTC.")
    print(W + "  M1: one-minute candles; calendar-day window in Brasilia time.")
    print(Y + "  Both ingestion workflows will run sequentially.")
    print(B + _line())
    if input(Y + "\n  Start H1 + M1 ingestion? [S/n]: " + W).strip().lower() not in ("", "s", "sim"):
        print(Y + "\n  Operation cancelled.")
        _pause()
        return

    started = datetime.now(timezone.utc).isoformat()
    outcomes = []
    for label, module, extra in (
        ("H1", "src.ingestion.market_ingestion", ()),
        ("M1", "src.ingestion.trade2_geo_trade_v2", ("--no-open-db",)),
    ):
        print()
        print(B + _line("═"))
        print(C + f"  STARTING {label} INGESTION")
        print(B + _line("═"))
        code = _run_workflow(label, module, selected, extra)
        status = "SUCCESS" if code == 0 else ("INTERRUPTED" if code == 130 else "FAILED")
        outcomes.append({"workflow": label, "exit_code": code, "status": status})
        print((G if code == 0 else R) + f"\n  {label}: {status} (exit code {code})")
        if code == 130:
            break

    _history_write({
        "started_at_utc": started,
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "selected_date": selected,
        "workflows": outcomes,
        "overall_status": "SUCCESS" if len(outcomes) == 2 and all(x["exit_code"] == 0 for x in outcomes) else "PARTIAL_OR_FAILED",
    })
    _pause()


def _mt5_session(action: Callable) -> None:
    try:
        import MetaTrader5 as mt5
    except ImportError:
        print(R + "  Biblioteca MetaTrader5 não instalada neste ambiente.")
        return
    connected = False
    try:
        if not mt5.initialize(path=DEFAULT_TERMINAL, timeout=120000):
            print(R + f"  Falha ao inicializar MT5: {mt5.last_error()}")
            return
        connected = True
        action(mt5)
    except Exception as exc:
        print(R + f"  Erro na consulta MT5: {exc}")
    finally:
        if connected:
            mt5.shutdown()


def _universe() -> None:
    _header("INSTRUMENT UNIVERSE")

    def show(mt5) -> None:
        symbols = mt5.symbols_get()
        if symbols is None:
            print(R + f"  symbols_get falhou: {mt5.last_error()}")
            return
        visible = sum(bool(getattr(item, "visible", False)) for item in symbols)
        print(C + f"  Instrumentos retornados pelo servidor: {len(symbols):,}")
        print(C + f"  Instrumentos visíveis no Market Watch: {visible:,}")
        print(DIM + "\n  A ingestão utiliza o universo retornado por symbols_get().")
        print(DIM + "  Disponibilidade e histórico dependem do servidor MT5 conectado.")

    _mt5_session(show)
    _pause()


def _diagnostics() -> None:
    _header("METATRADER 5 DIAGNOSTICS")

    def show(mt5) -> None:
        print(C + f"  MT5 version : {mt5.version()}")
        account = mt5.account_info()
        if account is None:
            print(Y + f"  Conta não autenticada: {mt5.last_error()}")
        else:
            print(G + "  Conexão autenticada")
            print(C + f"  Login      : {account.login}")
            print(C + f"  Servidor   : {account.server}")
            print(C + f"  Moeda      : {account.currency}")
        terminal = mt5.terminal_info()
        if terminal is not None:
            print(C + f"  Terminal   : {getattr(terminal, 'name', 'MetaTrader 5')}")
            print(C + f"  Connected  : {getattr(terminal, 'connected', 'n/a')}")

    _mt5_session(show)
    _pause()


def _execution_history() -> None:
    _header("EXECUTION HISTORY")
    entries = _history_read()
    if not entries:
        print(Y + "  Nenhuma execução iniciada pelo menu foi registrada.")
    else:
        for item in reversed(entries[-12:]):
            print(C + f"  {item.get('started_at_utc', 'n/a')}")
            print(W + f"  Data: {item.get('selected_date', 'n/a')} | Status: {item.get('overall_status', 'n/a')}")
            for workflow in item.get("workflows", []):
                color = G if workflow.get("exit_code") == 0 else R
                print(color + f"    {workflow.get('workflow')}: {workflow.get('status')} (code {workflow.get('exit_code')})")
            print(DIM + "  " + _line("·", 68))
    print(DIM + f"\n  Histórico local: {HISTORY_FILE}")
    _pause()


def _system_info() -> None:
    _header("SYSTEM INFORMATION")
    print(C + "  GEO_TRADE version : 0.1.0")
    print(C + f"  Python            : {platform.python_version()}")
    print(C + f"  Platform          : {platform.platform()}")
    print(C + f"  Executable        : {sys.executable}")
    print(C + f"  MT5 terminal      : {DEFAULT_TERMINAL}")
    print(C + f"  History           : {HISTORY_FILE}")
    _pause()


def _about() -> None:
    _header("ABOUT GEO_TRADE")
    print(W + "  GEO_TRADE | NR TECH")
    print(C + "  Financial Data & Quantitative Analytics")
    print()
    print(W + "  Python package: historical market-data ingestion from MetaTrader 5.")
    print(W + "  H1: OHLC validation, quantitative features and CSV export.")
    print(W + "  M1: historical candles, metadata and SQLite persistence.")
    print()
    print(DIM + "  The connected broker/server determines the available instruments")
    print(DIM + "  and historical coverage. No universal market coverage is implied.")
    print(DIM + f"\n  Source: {GITHUB}")
    _pause()


def run_terminal() -> int:
    actions = {
        "1": _ingestion,
        "2": _universe,
        "3": _diagnostics,
        "4": _execution_history,
        "5": _system_info,
        "6": _about,
    }
    while True:
        _header()
        print(W + "  DATA OPERATIONS")
        print(C + "   [1]  Global Historical Ingestion       " + DIM + "H1 + M1")
        print()
        print(W + "  MARKET CONNECTIVITY")
        print(C + "   [2]  Instrument Universe               " + DIM + "MT5 catalog")
        print(C + "   [3]  MetaTrader 5 Diagnostics          " + DIM + "connection")
        print()
        print(W + "  GOVERNANCE & SYSTEM")
        print(C + "   [4]  Execution History                 " + DIM + "local audit")
        print(C + "   [5]  System Information                " + DIM + "runtime")
        print(C + "   [6]  About GEO_TRADE                   " + DIM + "platform")
        print()
        print(R + "   [0]  Exit")
        print(B + _line("─"))
        choice = input(W + "  Select an option > " + C).strip()
        if choice == "0":
            print(C + "\n  GEO_TRADE terminal closed.")
            return 0
        action = actions.get(choice)
        if action:
            try:
                action()
            except KeyboardInterrupt:
                print(Y + "\n  Operação interrompida pelo usuário.")
                time.sleep(0.5)
        else:
            print(R + "\n  Invalid option.")
            time.sleep(0.8)
