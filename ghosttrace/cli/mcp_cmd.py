"""ghosttrace mcp — start the local MCP server (stdio)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

console = Console()


def mcp_serve(
    sessions_root: Path | None = typer.Option(
        None,
        "--sessions-root",
        help="Override path to .ghosttrace/sessions",
        exists=False,
        file_okay=False,
        dir_okay=True,
    ),
) -> None:
    """Start the GhostTrace MCP server on stdio (for Cursor / MCP clients)."""
    # Import lazily so CLI still works if mcp extra is missing.
    try:
        from ghosttrace.mcp.server import create_server
    except ModuleNotFoundError as exc:
        console.print(
            "[red]MCP dependency missing.[/red] Install with:\n"
            '  pip install "mcp>=1.2,<2"\n'
            f"Detail: {exc}"
        )
        raise typer.Exit(code=1)

    root = sessions_root.resolve() if sessions_root else None
    server = create_server(root)
    # Running stdio — do not print banners to stdout (corrupts MCP framing).
    server.run(transport="stdio")
