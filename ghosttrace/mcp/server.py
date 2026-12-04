"""GhostTrace MCP server — read-only runtime evidence for coding agents.

Security posture (v0.1):
- Read-only tools only
- No shell execution
- No source upload
- Session IDs validated before filesystem access
- Serves only local .ghosttrace/sessions under the working directory
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from ghosttrace.mcp.query import TraceQueryLayer
from ghosttrace.mcp.tools import register_tools


def create_server(sessions_root: Path | str | None = None) -> FastMCP:
    """Build the FastMCP server with GhostTrace tools registered."""
    if sessions_root is None:
        env_root = os.environ.get("GHOSTTRACE_SESSIONS")
        sessions_root = Path(env_root) if env_root else Path.cwd() / ".ghosttrace" / "sessions"

    mcp = FastMCP(
        "ghosttrace",
        instructions=(
            "GhostTrace exposes local Python runtime evidence. "
            "Use these tools to inspect recorded executions instead of guessing "
            "from source alone. All tools are read-only."
        ),
    )
    query = TraceQueryLayer(sessions_root)
    register_tools(mcp, query)
    return mcp


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="ghosttrace-mcp")
    parser.add_argument(
        "--sessions-root",
        default=None,
        help="Path to .ghosttrace/sessions (default: ./ .ghosttrace/sessions or GHOSTTRACE_SESSIONS)",
    )
    args = parser.parse_args(argv)
    root = Path(args.sessions_root).resolve() if args.sessions_root else None
    server = create_server(root)
    # stdio transport — standard for Cursor / Claude Desktop MCP
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
