"""GhostTrace CLI entry point."""

from __future__ import annotations

import typer
from rich.console import Console

from ghosttrace import __version__
from ghosttrace.cli import clean as clean_cmd
from ghosttrace.cli import compare
from ghosttrace.cli import inspect as inspect_cmd
from ghosttrace.cli import mcp_cmd
from ghosttrace.cli import report as report_cmd
from ghosttrace.cli import run as run_cmd
from ghosttrace.cli import ui as ui_cmd

app = typer.Typer(
    name="ghosttrace",
    help="GhostTrace — local-first runtime intelligence for Python.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()

app.command("run")(run_cmd.run)
app.command("inspect")(inspect_cmd.inspect_session)
app.command("sessions")(inspect_cmd.list_sessions)
app.command("report")(report_cmd.report)
app.command("clean")(clean_cmd.clean)
app.command("compare")(compare.compare)
app.command("mcp")(mcp_cmd.mcp_serve)
app.command("ui")(ui_cmd.ui)


@app.callback()
def _root(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Show version and exit.",
        is_eager=True,
    ),
) -> None:
    if version:
        console.print(f"ghosttrace {__version__}")
        raise typer.Exit()


if __name__ == "__main__":
    app()
