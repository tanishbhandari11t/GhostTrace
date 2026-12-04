"""MCP server package — read-only agent evidence interface."""

from ghosttrace.mcp.query import TraceQueryLayer
from ghosttrace.mcp.server import create_server

__all__ = ["TraceQueryLayer", "create_server"]
