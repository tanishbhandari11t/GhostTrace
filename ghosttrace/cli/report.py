"""ghosttrace report — generate a full local investigation report."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console

from ghosttrace.cli.render import render_investigation
from ghosttrace.engine.report import ReportBuilder
from ghosttrace.storage.sessions import SessionStore

console = Console()


def _store() -> SessionStore:
    return SessionStore(Path.cwd() / ".ghosttrace" / "sessions")


def report(
    session_id: str | None = typer.Argument(
        None,
        help="Session ID (defaults to latest)",
    ),
    json_out: bool = typer.Option(
        False,
        "--json",
        help="Emit machine-readable JSON instead of Rich output",
    ),
    save: Path | None = typer.Option(
        None,
        "--save",
        help="Write the report JSON to this path",
        writable=True,
    ),
) -> None:
    """Generate a local investigation report for a recorded session."""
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
    payload = investigation.to_dict()

    if save is not None:
        save.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        console.print(f"[dim]Wrote[/dim] [cyan]{save}[/cyan]")

    if json_out:
        # Plain stdout JSON for IDE / agent consumers — no Rich wrapping.
        import sys

        sys.stdout.write(json.dumps(payload, ensure_ascii=False))
        sys.stdout.write("\n")
        return

    render_investigation(console, investigation, events=events, title="GHOSTTRACE REPORT")
