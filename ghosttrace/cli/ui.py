"""ghosttrace ui — launch the interactive cockpit."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

console = Console()


def ui(
    project: Path = typer.Option(
        None,
        "--project",
        help="Project directory containing .ghosttrace/sessions (default: cwd)",
        exists=True,
        file_okay=False,
        dir_okay=True,
    ),
) -> None:
    """Open the GhostTrace cyberpunk debugging cockpit (Textual TUI)."""
    try:
        from ghosttrace.tui.app import run_tui
    except ModuleNotFoundError as exc:
        console.print(
            "[red]Textual is required for the cockpit UI.[/red]\n"
            '  pip install "textual>=0.80"\n'
            f"Detail: {exc}"
        )
        raise typer.Exit(code=1)

    cwd = project.resolve() if project else Path.cwd()
    run_tui(cwd=cwd)
