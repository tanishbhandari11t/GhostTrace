"""Shared Rich rendering for investigation reports."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.tree import Tree

from ghosttrace.engine.call_tree import CallTreeBuilder
from ghosttrace.engine.exception_analyzer import FailureKind
from ghosttrace.engine.report import FindingConfidence, InvestigationReport
from ghosttrace.runtime.events import EventType, TraceEvent


def _kind_style(kind: FailureKind) -> str:
    return {
        FailureKind.NONE: "green",
        FailureKind.ASSERTION_FAILURE: "yellow",
        FailureKind.PYTHON_EXCEPTION: "red",
        FailureKind.SYSTEM_EXIT: "yellow",
        FailureKind.UNKNOWN: "magenta",
    }.get(kind, "white")


def render_investigation(
    console: Console,
    report: InvestigationReport,
    *,
    events: list[TraceEvent] | None = None,
    title: str = "GHOSTTRACE INVESTIGATION",
) -> None:
    kind = report.failure.kind
    style = _kind_style(kind)
    header = (
        f"[bold magenta]{title}[/bold magenta]\n"
        f"  Session:  [cyan]{report.session_id}[/cyan]\n"
        f"  Status:   [{style}]{report.status}[/{style}]  exit={report.exit_code}\n"
        f"  Target:   {report.target}\n"
        f"  Evidence: {report.event_count} events, {report.snapshot_count} snapshots"
    )
    console.print(Panel(header, border_style="magenta"))

    if kind != FailureKind.NONE:
        console.print(f"\n[bold {_kind_style(kind)}]Failure[/bold {_kind_style(kind)}]")
        console.print(f"  Kind:      [{style}]{kind.value}[/{style}]")
        if report.failure.exception_type:
            console.print(
                f"  Exception: [red]{report.failure.exception_type}[/red]: "
                f"{report.failure.message}"
            )
        console.print(f"  Location:  {report.failure.location}")
        if report.failure.function:
            console.print(f"  Function:  {report.failure.function}()")
        if report.failure.event_id is not None:
            console.print(f"  Event:     #{report.failure.event_id}")
        if report.failure.uncaught:
            console.print("  [red]Uncaught[/red]")

    if report.call_chain:
        console.print("\n[bold cyan]Call Chain[/bold cyan]")
        for i, name in enumerate(report.call_chain):
            pad = "  " * i
            arrow = "-> " if i else ""
            console.print(f"  {pad}{arrow}{name}()")

    if events:
        roots = CallTreeBuilder().build(events)
        if roots:
            console.print("\n[bold cyan]Call Tree[/bold cyan]")
            tree = Tree("[bold]execution[/bold]")

            def add_nodes(parent, nodes):
                for node in nodes:
                    label = f"{node.function}()"
                    if node.exception:
                        label = f"[red]{label} ! {node.exception}[/red]"
                    branch = parent.add(label)
                    add_nodes(branch, node.children)

            add_nodes(tree, roots)
            console.print(tree)

    # Variables — de-dupe by name+function, show last occurrence
    if report.variables:
        console.print("\n[bold magenta]Captured Locals[/bold magenta]")
        table = Table(show_header=True, box=None, padding=(0, 2))
        table.add_column("variable")
        table.add_column("value")
        table.add_column("where", style="dim")
        seen: set[tuple[str, str | None]] = set()
        # Show most recent first
        for var in reversed(report.variables):
            key = (str(var.get("name")), var.get("function"))
            if key in seen:
                continue
            seen.add(key)
            name = str(var.get("name"))
            value_str = repr(var.get("value"))
            if len(value_str) > 72:
                value_str = value_str[:69] + "..."
            style = "red" if var.get("redacted") else "green"
            where = var.get("function") or "?"
            file_name = Path(var["file"]).name if var.get("file") else "?"
            line = var.get("line")
            table.add_row(name, f"[{style}]{value_str}[/{style}]", f"{where} @ {file_name}:{line}")
            if len(seen) >= 16:
                break
        console.print(table)

    if report.suspicious:
        console.print("\n[bold yellow]Suspicious Values[/bold yellow] [dim](heuristic)[/dim]")
        for item in report.suspicious:
            conf = item.confidence.value
            console.print(
                f"  • [yellow]{item.name}[/yellow] = {item.value!r}"
                f"  [dim][{conf}][/dim]"
            )
            console.print(f"    {item.reason}")
            if item.function:
                console.print(f"    at {item.function}()")

    if report.recent_events:
        console.print("\n[bold]Recent Events Before Failure[/bold]")
        for ev in report.recent_events:
            loc = ""
            if ev.get("file") and ev.get("line") is not None:
                loc = f" {ev['file']}:{ev['line']}"
            extra = ""
            if ev.get("type") == EventType.EXCEPTION.value:
                extra = f"  {ev.get('exception_type')}: {ev.get('message')}"
            elif ev.get("return_type"):
                extra = f"  -> {ev['return_type']}"
            console.print(
                f"  #{ev['event_id']:<4} {ev['type']:<16} "
                f"{ev.get('function') or '-'}(){loc}{extra}"
            )

    if report.notes:
        console.print("\n[dim]Notes[/dim]")
        for note in report.notes:
            console.print(f"  • {note}")

    console.print(f"\n  Trace path: [cyan]{report.session_path}[/cyan]\n")
