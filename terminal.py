"""
GEO_TRADE | NR TECH
GLOBAL MARKET INTELLIGENCE
Python terminal prototype — run with: py terminal.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import sqlite3
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

try:
    from rich import box
    from rich.console import Console
    from rich.panel import Panel
    from rich.prompt import Confirm, Prompt
    from rich.table import Table
    from rich.text import Text
except ImportError:
    print("Dependência ausente. Instale com: py -m pip install '.[terminal]'")
    raise SystemExit(1)

try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None


APP_NAME = "GEO_TRADE"
VERSION = "0.2.0-terminal"
AUTHOR = "Nadison Roberto"
ORGANIZATION = "NR DATA / NR TECH"
REPOSITORY = "https://github.com/nrdataanalysis-1908/GEO_TRADE"
COPYRIGHT = "Copyright © 2026 Nadison Roberto"
BRASILIA = ZoneInfo("America/Sao_Paulo")
ROOT = Path(__file__).resolve().parent
H1_ENGINE = ROOT / "src" / "ingestion" / "market_ingestion.py"
M1_ENGINE = ROOT / "src" / "ingestion" / "trade2_geo_trade_v2.py"
DEFAULT_TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"
DEFAULT_DB = Path.home() / "Downloads" / "geo_trade_completo.db"

CONFIG_DIR = Path(os.getenv("APPDATA", Path.home())) / "NR TECH" / "GEO_TRADE"
CONFIG_FILE = CONFIG_DIR / "config.json"
EXPORT_DIR = ROOT / "data" / "exports"

console = Console()


def load_config() -> dict[str, Any]:
    config: dict[str, Any] = {"terminal_path": DEFAULT_TERMINAL}
    try:
        if CONFIG_FILE.exists():
            saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                config.update(saved)
    except (OSError, json.JSONDecodeError):
        console.print("[yellow]Configuração inválida; valores padrão em uso.[/yellow]")
    return config


def save_config(config: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def header() -> None:
    console.clear()
    brand = Text()
    brand.append("GEO_TRADE\n", style="bold bright_cyan")
    brand.append("GLOBAL MARKET INTELLIGENCE", style="bold white")
    subtitle = (
        "[bright_cyan]NR DATA / NR TECH[/bright_cyan]  •  "
        "[white]Financial Market Data Extraction & Quantitative Analytics[/white]\n"
        f"[dim]Developed by {AUTHOR}  |  Version {VERSION}[/dim]\n"
        f"[dim]{REPOSITORY}[/dim]\n"
        f"[dim]{COPYRIGHT}  |  MIT License[/dim]"
    )
    console.print(
        Panel(
            brand,
            subtitle=subtitle,
            border_style="bright_cyan",
            box=box.DOUBLE,
            padding=(1, 3),
        )
    )
    console.print()


def pause() -> None:
    console.input("\n[dim]Pressione ENTER para retornar ao menu...[/dim]")


def parse_date_input(value: str) -> date:
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise ValueError("Data inválida. Utilize AAAA-MM-DD ou DD/MM/AAAA.")


def default_ingestion_date() -> date:
    return datetime.now(BRASILIA).date() - timedelta(days=1)


def get_mt5_path(config: dict[str, Any]) -> str:
    return str(config.get("terminal_path") or "").strip()


def initialize_mt5(config: dict[str, Any]) -> bool:
    if mt5 is None:
        console.print("[red]Biblioteca MetaTrader5 não instalada.[/red]")
        console.print("[yellow]Instale no Windows: py -m pip install MetaTrader5[/yellow]")
        return False

    path = get_mt5_path(config)
    kwargs: dict[str, Any] = {"timeout": 120000}
    if path:
        kwargs["path"] = path
    if not mt5.initialize(**kwargs):
        console.print(f"[red]Falha ao inicializar MT5: {mt5.last_error()}[/red]")
        return False
    return True


def run_engine(label: str, script: Path, selected_date: date, terminal_path: str,
               extra_args: list[str] | None = None) -> int:
    if not script.is_file():
        console.print(f"[red]Motor {label} não encontrado: {script}[/red]")
        return 2

    command = [
        sys.executable,
        str(script),
        "--date",
        selected_date.isoformat(),
        "--terminal-path",
        terminal_path,
    ]
    if extra_args:
        command.extend(extra_args)

    console.print(Panel(
        f"[bold bright_cyan]{label}[/bold bright_cyan]\n"
        f"Data selecionada: {selected_date:%d/%m/%Y}\n"
        "Universo: todos os instrumentos disponibilizados pelo MT5",
        border_style="bright_cyan",
    ))
    console.print("[dim]A execução será realizada pelo motor Python existente.[/dim]\n")
    try:
        completed = subprocess.run(command, cwd=ROOT, check=False)
        return int(completed.returncode)
    except OSError as exc:
        console.print(f"[red]Não foi possível iniciar {label}: {exc}[/red]")
        return 1


def global_market_ingestion(config: dict[str, Any]) -> None:
    header()
    console.print("[bold bright_cyan]GLOBAL MARKET INGESTION[/bold bright_cyan]\n")
    default_date = default_ingestion_date()
    raw_date = Prompt.ask(
        "Data da extração (Brasília)",
        default=default_date.isoformat(),
    )
    try:
        selected_date = parse_date_input(raw_date)
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        pause()
        return

    today = datetime.now(BRASILIA).date()
    if selected_date > today:
        console.print("[red]A data não pode estar no futuro.[/red]")
        pause()
        return

    if not Confirm.ask(
        f"Executar ingestão global H1 + M1 para {selected_date:%d/%m/%Y}?",
        default=True,
    ):
        return

    terminal_path = get_mt5_path(config)
    results: list[tuple[str, int]] = []
    with console.status("[bright_cyan]Executando motores de ingestão..."):
        # H1 and M1 are independent, established engines. No symbol or
        # timeframe selection is exposed in the global ingestion workflow.
        pass

    h1_status = run_engine(
        "H1 — Market Features & CSV",
        H1_ENGINE,
        selected_date,
        terminal_path,
        ["--output-dir", str(EXPORT_DIR)],
    )
    results.append(("H1", h1_status))

    m1_status = run_engine(
        "M1 — Historical Candles & Database",
        M1_ENGINE,
        selected_date,
        terminal_path,
        ["--no-open-db"],
    )
    results.append(("M1", m1_status))

    table = Table(title="Resultado da ingestão", box=box.ROUNDED)
    table.add_column("Motor", style="bright_cyan")
    table.add_column("Exit code", justify="right")
    table.add_column("Estado")
    for name, code in results:
        state = "[green]Concluído[/green]" if code == 0 else "[red]Com erro[/red]"
        table.add_row(name, str(code), state)
    console.print(table)
    pause()


def instrument_catalog(config: dict[str, Any]) -> None:
    header()
    console.print("[bold bright_cyan]INSTRUMENT CATALOG[/bold bright_cyan]\n")
    if not initialize_mt5(config):
        pause()
        return
    try:
        query = Prompt.ask(
            "Filtro opcional (ENTER lista todos)",
            default="",
        ).strip().casefold()
        with console.status("[bright_cyan]Consultando universo de instrumentos do MT5..."):
            symbols = mt5.symbols_get()
        if symbols is None:
            console.print(f"[red]Falha ao consultar instrumentos: {mt5.last_error()}[/red]")
            return

        matches = [
            item for item in symbols
            if not query
            or query in item.name.casefold()
            or query in (item.description or "").casefold()
            or query in (item.path or "").casefold()
        ]
        table = Table(
            title=f"Instrumentos encontrados: {len(matches):,}",
            box=box.SIMPLE_HEAVY,
        )
        table.add_column("Símbolo", style="bright_cyan")
        table.add_column("Descrição")
        table.add_column("Categoria / Path")
        table.add_column("Visível", justify="center")
        for item in matches[:150]:
            table.add_row(
                item.name,
                (item.description or "—")[:42],
                (item.path or "—")[:34],
                "Sim" if item.visible else "Não",
            )
        console.print(table)
        if len(matches) > 150:
            console.print("[dim]Exibindo 150 registros. Utilize o filtro para refinar a consulta.[/dim]")
    finally:
        mt5.shutdown()
    pause()


def metatrader_connection(config: dict[str, Any]) -> None:
    header()
    console.print("[bold bright_cyan]METATRADER CONNECTION[/bold bright_cyan]\n")
    current = get_mt5_path(config)
    console.print(f"Caminho configurado: [cyan]{current or '(automático)'}[/cyan]")
    new_path = Prompt.ask(
        "Novo caminho do terminal (ENTER mantém o atual)",
        default="",
    ).strip()
    if new_path:
        config["terminal_path"] = new_path.strip('"')
        save_config(config)
        current = get_mt5_path(config)
        console.print("[green]Caminho salvo na configuração local.[/green]")

    if Confirm.ask("Testar conexão com o MetaTrader 5?", default=True):
        if initialize_mt5(config):
            try:
                version = mt5.version()
                terminal = mt5.terminal_info()
                account = mt5.account_info()
                console.print("[green]Conexão inicializada.[/green]")
                console.print(f"Versão MT5: {version}")
                console.print(
                    "Terminal conectado: "
                    + ("Sim" if terminal and terminal.connected else "Não")
                )
                console.print(
                    "Sessão autenticada: "
                    + ("Sim" if account is not None else "Não")
                )
                if account is not None:
                    console.print(f"Servidor: {account.server}")
            finally:
                mt5.shutdown()
    pause()


def ingestion_history() -> None:
    header()
    console.print("[bold bright_cyan]INGESTION HISTORY[/bold bright_cyan]\n")
    table = Table(box=box.ROUNDED)
    table.add_column("Artefato", style="bright_cyan")
    table.add_column("Localização")
    table.add_column("Última modificação")
    table.add_column("Tamanho", justify="right")

    files: list[Path] = []
    if EXPORT_DIR.exists():
        files.extend(EXPORT_DIR.rglob("*.csv"))
    if DEFAULT_DB.is_file():
        files.append(DEFAULT_DB)

    if not files:
        console.print("[yellow]Nenhum arquivo de histórico encontrado nos locais configurados.[/yellow]")
        console.print(f"[dim]Exportações H1: {EXPORT_DIR}[/dim]")
        console.print(f"[dim]Banco M1 padrão: {DEFAULT_DB}[/dim]")
        pause()
        return

    for path in sorted(files, key=lambda item: item.stat().st_mtime, reverse=True)[:40]:
        stat = path.stat()
        table.add_row(
            path.name,
            str(path.parent),
            datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            f"{stat.st_size:,} bytes",
        )
    console.print(table)

    if DEFAULT_DB.is_file():
        try:
            with sqlite3.connect(f"file:{DEFAULT_DB.as_posix()}?mode=ro", uri=True) as conn:
                tables = {
                    row[0] for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                if "candles" in tables:
                    count = conn.execute("SELECT COUNT(*) FROM candles").fetchone()[0]
                    instruments = conn.execute(
                        "SELECT COUNT(DISTINCT symbol) FROM candles"
                    ).fetchone()[0]
                    console.print(
                        f"\n[bright_cyan]SQLite M1:[/bright_cyan] "
                        f"{count:,} candles | {instruments:,} instrumentos distintos"
                    )
        except sqlite3.Error as exc:
            console.print(f"[yellow]Não foi possível ler o banco M1: {exc}[/yellow]")
    pause()


def system_diagnostics(config: dict[str, Any]) -> None:
    header()
    console.print("[bold bright_cyan]SYSTEM DIAGNOSTICS[/bold bright_cyan]\n")
    checks = Table(box=box.ROUNDED)
    checks.add_column("Componente", style="bright_cyan")
    checks.add_column("Estado")
    checks.add_column("Detalhe")

    checks.add_row("Aplicação", "[green]Disponível[/green]", f"{APP_NAME} {VERSION}")
    checks.add_row("Python", "[green]Disponível[/green]", sys.version.split()[0])
    checks.add_row("Sistema", "[green]Disponível[/green]", sys.platform)
    checks.add_row(
        "Motor H1",
        "[green]Encontrado[/green]" if H1_ENGINE.is_file() else "[red]Ausente[/red]",
        str(H1_ENGINE.relative_to(ROOT)),
    )
    checks.add_row(
        "Motor M1",
        "[green]Encontrado[/green]" if M1_ENGINE.is_file() else "[red]Ausente[/red]",
        str(M1_ENGINE.relative_to(ROOT)),
    )
    checks.add_row(
        "MetaTrader5",
        "[green]Instalado[/green]" if mt5 is not None else "[yellow]Não instalado[/yellow]",
        "Python package",
    )
    checks.add_row(
        "Rich",
        "[green]Instalado[/green]",
        "Interface de terminal",
    )
    checks.add_row(
        "Pandas",
        "[green]Instalado[/green]" if _module_available("pandas") else "[red]Ausente[/red]",
        "Dependência dos motores",
    )
    checks.add_row(
        "NumPy",
        "[green]Instalado[/green]" if _module_available("numpy") else "[red]Ausente[/red]",
        "Dependência dos motores",
    )
    path = get_mt5_path(config)
    checks.add_row(
        "Terminal MT5",
        "[green]Caminho encontrado[/green]" if path and Path(path).is_file()
        else "[yellow]Não confirmado[/yellow]",
        path or "Inicialização automática",
    )
    checks.add_row("Licença", "MIT", "Conforme LICENSE do repositório")
    checks.add_row("Repositório", "[bright_cyan]Oficial[/bright_cyan]", REPOSITORY)
    console.print(checks)
    pause()


def _module_available(module_name: str) -> bool:
    try:
        __import__(module_name)
        return True
    except ImportError:
        return False


def main() -> None:
    config = load_config()
    actions = {
        "1": lambda: global_market_ingestion(config),
        "2": lambda: instrument_catalog(config),
        "3": lambda: metatrader_connection(config),
        "4": ingestion_history,
        "5": lambda: system_diagnostics(config),
    }

    while True:
        header()
        menu = Table(
            box=box.ROUNDED,
            border_style="bright_cyan",
            show_header=False,
            pad_edge=True,
        )
        menu.add_column("Opção", style="bold bright_cyan", width=8)
        menu.add_column("Módulo", style="white")
        menu.add_row("[01]", "Global Market Ingestion")
        menu.add_row("[02]", "Instrument Catalog")
        menu.add_row("[03]", "MetaTrader Connection")
        menu.add_row("[04]", "Ingestion History")
        menu.add_row("[05]", "System Diagnostics")
        menu.add_row("[0]", "Exit terminal")
        console.print(
            Panel(
                menu,
                title="[bold bright_cyan]MAIN MENU[/bold bright_cyan]",
                border_style="bright_cyan",
            )
        )
        choice = Prompt.ask(
            "Selecione uma opção",
            choices=["0", "1", "2", "3", "4", "5"],
            default="1",
        )
        if choice == "0":
            console.print(
                "\n[bright_cyan]GEO_TRADE encerrado. NR DATA / NR TECH.[/bright_cyan]"
            )
            return
        actions[choice]()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[yellow]Operação interrompida pelo usuário.[/yellow]")
        raise SystemExit(130)
