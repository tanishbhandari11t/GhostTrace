"""ghosttrace compare — passing vs failing (or any two) trace sessions."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ghosttrace.engine.trace_diff import TraceDiffEngine
from ghosttrace.storage.sessions import SessionStore

console = Console()


def _store() -> SessionStore:
    return SessionStore(Path.cwd() / ".ghosttrace" / "sessions")


def compare(
    session_a: str = typer.Argument(..., help="Baseline session ID (often the passing run)"),
    session_b: str = typer.Argument(..., help="Candidate session ID (often the failing run)"),
    json_out: bool = typer.Option(False, "--json", help="Emit machine-readable JSON"),
) -> None:
    """Compare two recorded executions and locate the first meaningful divergence."""
    store = _store()
    try:
        meta_a = store.read_metadata(session_a)
        meta_b = store.read_metadata(session_b)
        events_a = store.load_events(session_a)
        events_b = store.load_events(session_b)
        snaps_a = store.load_snapshots(session_a)
        snaps_b = store.load_snapshots(session_b)
    except FileNotFoundError as exc:
        console.print(f"[red]Session not found:[/red] {exc}")
        raise typer.Exit(code=1)

    report = TraceDiffEngine().compare(
        meta_a=meta_a,
        meta_b=meta_b,
        events_a=events_a,
        events_b=events_b,
        snapshots_a=snaps_a,
        snapshots_b=snaps_b,
    )

    if json_out:
        import sys

        sys.stdout.write(json.dumps(report.to_dict(), ensure_ascii=False))
        sys.stdout.write("\n")
        raise typer.Exit(code=0 if report.conclusive else 3)

    status_style = "green" if report.conclusive else "yellow"
    header = (
        f"[bold magenta]TRACE DIFF[/bold magenta]\n"
        f"  Run A: [cyan]{session_a}[/cyan]  ({meta_a.status})\n"
        f"  Run B: [cyan]{session_b}[/cyan]  ({meta_b.status})\n"
        f"  Result: [{status_style}]"
        f"{'conclusive' if report.conclusive else 'inconclusive'}[/{status_style}]"
    )
    console.print(Panel(header, border_style="magenta"))

    stats = Table(show_header=False, box=None, padding=(0, 2))
    stats.add_row("Matched functions", str(report.matched_functions))
    stats.add_row("Added calls (B)", str(report.added_calls))
    stats.add_row("Removed calls (B)", str(report.removed_calls))
    stats.add_row("Changed values", str(report.changed_values))
    stats.add_row("Match ratio", f"{report.match_ratio:.2f}")
    console.print(stats)

    if report.first_divergence:
        d = report.first_divergence
        console.print("\n[bold yellow]FIRST MEANINGFUL DIVERGENCE[/bold yellow]")
        console.print(f"  Kind:     {d.kind}")
        if d.function:
            console.print(f"  Function: {d.function}()")
        if d.file:
            loc = f"{Path(d.file).name}:{d.line}" if d.line is not None else Path(d.file).name
            console.print(f"  Location: {loc}")
        console.print(f"  Detail:   {d.detail}")
        if d.event_a is not None or d.event_b is not None:
            console.print(
                f"  Evidence: A event #{d.event_a if d.event_a is not None else '-'}  "
                f"B event #{d.event_b if d.event_b is not None else '-'}"
            )
        for vd in d.values[:8]:
            console.print(
                f"    [cyan]{vd.name}[/cyan]: "
                f"[green]{vd.value_a!r}[/green] → [red]{vd.value_b!r}[/red]"
            )
    else:
        console.print(f"\n[dim]{report.reason}[/dim]")

    if report.value_diffs and (
        not report.first_divergence or report.first_divergence.kind != "value_change"
    ):
        console.print("\n[bold]Value differences[/bold]")
        for vd in report.value_diffs[:12]:
            console.print(
                f"  {vd.function or '?'}::[cyan]{vd.name}[/cyan]: "
                f"{vd.value_a!r} → {vd.value_b!r}"
            )

    if report.notes:
        console.print("\n[dim]Notes[/dim]")
        for note in report.notes:
            console.print(f"  • {note}")

    console.print()
    raise typer.Exit(code=0 if report.conclusive else 3)
