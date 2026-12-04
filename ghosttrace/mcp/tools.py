"""MCP tool registrations — thin wrappers over TraceQueryLayer."""

from __future__ import annotations

from typing import Any

from ghosttrace.mcp.query import TraceQueryError, TraceQueryLayer


def _ok(data: dict[str, Any]) -> dict[str, Any]:
    return data


def _err(exc: Exception) -> dict[str, Any]:
    return {"error": type(exc).__name__, "message": str(exc)}


def register_tools(mcp, query: TraceQueryLayer) -> None:
    """Attach read-only GhostTrace tools to a FastMCP server instance."""

    @mcp.tool()
    def list_sessions(limit: int = 20) -> dict[str, Any]:
        """List local GhostTrace recording sessions (newest first)."""
        try:
            return _ok({"sessions": query.list_sessions(limit=limit)})
        except Exception as exc:  # noqa: BLE001 — surface to agent
            return _err(exc)

    @mcp.tool()
    def get_latest_trace() -> dict[str, Any]:
        """Get the latest session investigation summary (failure, chain, vars)."""
        try:
            return _ok(query.get_latest_trace())
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    @mcp.tool()
    def get_exception_context(session_id: str | None = None) -> dict[str, Any]:
        """Get failure/exception context for a session (defaults to latest)."""
        try:
            return _ok(query.get_exception_context(session_id))
        except TraceQueryError as exc:
            return _err(exc)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    @mcp.tool()
    def get_call_chain(session_id: str | None = None) -> dict[str, Any]:
        """Get the function call chain / tree text for a session."""
        try:
            return _ok(query.get_call_chain(session_id))
        except TraceQueryError as exc:
            return _err(exc)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    @mcp.tool()
    def get_variable_history(
        session_id: str | None = None,
        name: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Get captured local variables (optionally filter by variable name)."""
        try:
            return _ok(query.get_variable_history(session_id, name=name, limit=limit))
        except TraceQueryError as exc:
            return _err(exc)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    @mcp.tool()
    def compare_traces(session_a: str, session_b: str) -> dict[str, Any]:
        """Compare two sessions and return the full trace-diff report."""
        try:
            return _ok(query.compare_traces(session_a, session_b))
        except TraceQueryError as exc:
            return _err(exc)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    @mcp.tool()
    def get_first_divergence(session_a: str, session_b: str) -> dict[str, Any]:
        """Return only the first meaningful divergence between two sessions."""
        try:
            return _ok(query.get_first_divergence(session_a, session_b))
        except TraceQueryError as exc:
            return _err(exc)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)
