"""ghosttrace inspect / sessions — read recorded evidence."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from ghosttrace.cli.render import render_investigation
from ghosttrace.engine.report import ReportBuilder
from ghosttrace.storage.sessions import SessionStore

console = Console()


def _store() -> SessionStore:
    return SessionStore(Path.cwd() / ".ghosttrace" / "sessions")


def list_sessions() -> None:
    """List local GhostTrace recording sessions."""
    store = _store()
    sessions = store.list_sessions()
    if not sessions:
        console.print("[dim]No sessions found in .ghosttrace/sessions/[/dim]")
        raise typer.Exit()

    table = Table(title="GhostTrace Sessions", border_style="magenta")
    table.add_column("Session", style="cyan")
    table.add_column("Status")
    table.add_column("Exit")
    table.add_column("Target")
    table.add_column("Snaps")
    table.add_column("Started")
    for s in sessions:
        status_style = "green" if s.status == "ok" else "red"
        table.add_row(
            s.session_id,
            f"[{status_style}]{s.status}[/{status_style}]",
            str(s.exit_code if s.exit_code is not None else "-"),
            Path(s.target).name if s.target else "-",
            str(getattr(s, "snapshot_count", 0) or 0),
            s.started_at,
        )
    console.print(table)


def inspect_session(
    session_id: str | None = typer.Argument(
        None,
        help="Session ID (defaults to latest)",
    ),
) -> None:
    """Inspect a recorded session with a full investigation summary."""
    store = _store()
    if session_id is None:
        latest = store.latest()
        if latest is None:
            console.print("[red]No sessions found.[/red] Run `ghosttrace run <script>` first.")
            raise typer.Exit(code=1)
        session_id = latest.session_id

    try:
        meta = store.read_metadata(session_id)
        events = store.load_events(session_id)
        snapshots = store.load_snapshots(session_id)
    except FileNotFoundError:
        console.print(f"[red]Session not found:[/red] {session_id}")
        raise typer.Exit(code=1)

    investigation = ReportBuilder().build(
        meta=meta,
        events=events,
        snapshots=snapshots,
        session_dir=store.session_dir(session_id),
    )
    render_investigation(
        console,
        investigation,
        events=events,
        title="GHOSTTRACE INSPECT",
    )
