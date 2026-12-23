"""Command-line entry point for the GEO_TRADE ingestion workflows."""

from __future__ import annotations

import sys

__version__ = "0.1.0"

_HELP = """GEO_TRADE command-line interface

Usage:
  geotrade                 Open the interactive terminal.
  geotrade menu             Open the interactive terminal.
  geotrade --version
  geotrade --help
  geotrade h1 [H1 ingestion options]
  geotrade m1 [M1 ingestion options]

Commands:
  menu  Open the GEO_TRADE interactive command center.
  h1    Run the H1 feature-engineering and CSV ingestion workflow.
  m1    Run the M1 historical-candle and SQLite ingestion workflow.

Run 'geotrade h1 --help' or 'geotrade m1 --help' for workflow options.
"""


def main(argv: list[str] | None = None) -> int:
    """Dispatch to the interactive terminal or existing H1/M1 workflows."""
    arguments = list(sys.argv[1:] if argv is None else argv)

    if not arguments or arguments[0] == "menu":
        from src.terminal import run_terminal
        return int(run_terminal())

    if arguments[0] in {"-h", "--help"}:
        print(_HELP)
        return 0

    command = arguments.pop(0)

    if command in {"-V", "--version"}:
        print(f"geotrade {__version__}")
        return 0

    if command not in {"h1", "m1"}:
        print(f"Unknown command: {command}\n")
        print(_HELP)
        return 2

    original_argv = sys.argv
    try:
        sys.argv = [f"{original_argv[0]} {command}", *arguments]
        if command == "h1":
            from src.ingestion.market_ingestion import main as workflow_main
        else:
            from src.ingestion.trade2_geo_trade_v2 import main as workflow_main
        result = workflow_main()
        return 0 if result is None else int(result)
    finally:
        sys.argv = original_argv


if __name__ == "__main__":
    raise SystemExit(main())
