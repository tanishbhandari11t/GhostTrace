"""ghosttrace run — execute a script under instrumentation."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from ghosttrace.engine.exception_analyzer import FailureKind
from ghosttrace.engine.report import ReportBuilder
from ghosttrace.runtime.events import new_session_id
from ghosttrace.storage.sessions import SessionStore

console = Console()


def run(
    script: Path = typer.Argument(..., exists=True, readable=True, help="Python script to run"),
    args: list[str] = typer.Argument(None, help="Arguments forwarded to the script"),
    project_root: Path = typer.Option(
        None,
        "--project-root",
        help="Limit tracing to files under this directory (default: cwd)",
    ),
) -> None:
    """Run a Python script and record its execution."""
    cwd = Path.cwd()
    store = SessionStore(cwd / ".ghosttrace" / "sessions")
    session_id = new_session_id()
    session_dir = store.root / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    root = str((project_root or cwd).resolve())
    script_path = str(script.resolve())
    forwarded = args or []

    header = Text()
    header.append("GHOSTTRACE", style="bold magenta")
    header.append("\n  Session: ", style="dim")
    header.append(session_id, style="cyan")
    header.append("\n  Target:  ", style="dim")
    header.append(script_path, style="white")
    header.append("\n  Mode:    ", style="dim")
    header.append("flight-recorder", style="green")
    console.print(Panel(header, border_style="magenta", title="Runtime Intelligence"))

    cmd = [
        sys.executable,
        "-m",
        "ghosttrace.runtime.bootstrap",
        "--session-id",
        session_id,
        "--session-dir",
        str(session_dir),
        "--project-root",
        root,
        script_path,
        "--",
        *forwarded,
    ]

    console.print("[dim][OK][/dim] Runtime initialized")
    result = subprocess.run(cmd, cwd=str(cwd))
    exit_code = result.returncode

    try:
        meta = store.read_metadata(session_id)
        events = store.load_events(session_id)
        snapshots = store.load_snapshots(session_id)
    except Exception as exc:
        console.print(f"[red]Failed to read session:[/red] {exc}")
        raise typer.Exit(code=exit_code or 1)

    console.print(f"[dim][OK][/dim] Execution recorded — {len(events)} events")

    report = ReportBuilder().build(
        meta=meta,
        events=events,
        snapshots=snapshots,
        session_dir=session_dir,
    )

    if exit_code != 0 or report.failure.kind != FailureKind.NONE:
        kind = report.failure.kind.value
        console.print(f"[bold red][FAIL][/bold red] {kind}")
        if report.failure.exception_type:
            console.print(
                f"  Exception: [red]{report.failure.exception_type}[/red]: "
                f"{report.failure.message}"
            )
        console.print(f"  Location:  {report.failure.location}")
        if report.call_chain:
            chain = " -> ".join(f"{n}()" for n in report.call_chain)
            console.print(f"  Call chain: {chain}")
        if report.suspicious:
            top = report.suspicious[0]
            console.print(
                f"  Suspicious: [yellow]{top.name}={top.value!r}[/yellow] "
                f"[dim](heuristic)[/dim]"
            )
    else:
        console.print("[bold green][OK] Completed[/bold green]")

    console.print(f"\n  Trace saved:\n    [cyan]{session_dir}[/cyan]")
    console.print("  Run [bold]ghosttrace report[/bold] for the full investigation.\n")
    raise typer.Exit(code=exit_code)
