"""ghosttrace clean — delete old local recordings."""

from __future__ import annotations

import shutil
from pathlib import Path

import typer
from rich.console import Console

from ghosttrace.storage.sessions import SessionStore

console = Console()


def clean(
    older_than_hours: float | None = typer.Option(
        None,
        "--older-than",
        help="Delete sessions older than this many hours",
    ),
    session_id: str | None = typer.Option(
        None,
        "--session",
        help="Delete a specific session ID",
    ),
    all_sessions: bool = typer.Option(
        False,
        "--all",
        help="Delete all local sessions",
    ),
    yes: bool = typer.Option(
        False,
        "--yes",
        "-y",
        help="Do not prompt for confirmation",
    ),
) -> None:
    """Delete old or selected GhostTrace recordings from disk."""
    store = SessionStore(Path.cwd() / ".ghosttrace" / "sessions")
    sessions = store.list_sessions()
    if not sessions:
        console.print("[dim]No sessions to clean.[/dim]")
        raise typer.Exit()

    targets: list[str] = []

    if session_id:
        targets = [session_id]
    elif all_sessions:
        targets = [s.session_id for s in sessions]
    elif older_than_hours is not None:
        from datetime import datetime, timedelta, timezone

        cutoff = datetime.now(timezone.utc) - timedelta(hours=older_than_hours)
        for s in sessions:
            try:
                started = datetime.fromisoformat(s.started_at)
                if started.tzinfo is None:
                    started = started.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if started < cutoff:
                targets.append(s.session_id)
    else:
        console.print(
            "[yellow]Specify --all, --session ID, or --older-than HOURS.[/yellow]\n"
            "Example: ghosttrace clean --older-than 24 --yes"
        )
        raise typer.Exit(code=2)

    # Validate existence
    existing = []
    for sid in targets:
        path = store.session_dir(sid)
        if path.exists():
            existing.append(sid)
        else:
            console.print(f"[dim]skip missing[/dim] {sid}")

    if not existing:
        console.print("[dim]Nothing matched.[/dim]")
        raise typer.Exit()

    console.print(f"Will delete [red]{len(existing)}[/red] session(s):")
    for sid in existing:
        console.print(f"  • {sid}")

    if not yes:
        confirm = typer.confirm("Proceed?")
        if not confirm:
            console.print("Aborted.")
            raise typer.Exit()

    for sid in existing:
        path = store.session_dir(sid)
        shutil.rmtree(path, ignore_errors=False)
        console.print(f"[dim]deleted[/dim] {sid}")

    console.print(f"[green]Cleaned {len(existing)} session(s).[/green]")
