"""Instrumentation filters — keep GhostTrace out of its own traces."""

from __future__ import annotations

import os
from pathlib import Path

# Absolute path to the ghosttrace package root.
_PACKAGE_ROOT = Path(__file__).resolve().parents[1]


def is_ghosttrace_frame(filename: str | None) -> bool:
    """Return True if *filename* belongs to GhostTrace internals."""
    if not filename:
        return True

    # Synthetic / built-in frames.
    if filename.startswith("<") and filename.endswith(">"):
        return True

    try:
        resolved = Path(filename).resolve()
    except OSError:
        return False

    try:
        resolved.relative_to(_PACKAGE_ROOT)
        return True
    except ValueError:
        pass

    # Also filter by module path segments for editable installs / zip imports.
    normalized = filename.replace("\\", "/").lower()
    markers = (
        "/ghosttrace/runtime/",
        "/ghosttrace/engine/",
        "/ghosttrace/storage/",
        "/ghosttrace/cli/",
        "/ghosttrace/security/",
        "/ghosttrace/mcp/",
        "/ghosttrace/pytest_plugin/",
    )
    return any(marker in normalized for marker in markers)


_ALWAYS_SKIP_MARKERS = (
    "/lib/python",
    "/site-packages/",
    "/dist-packages/",
    "\\lib\\python",
    "\\site-packages\\",
    "\\dist-packages\\",
    "/_pytest/",
    "/pytest/",
    "/pluggy/",
    "\\_pytest\\",
    "\\pytest\\",
    "\\pluggy\\",
)


def should_trace_file(filename: str | None, project_root: str | None = None) -> bool:
    """Decide whether a file should produce instrumentation events.

    If *project_root* is set, only files under that root are traced
    (excluding GhostTrace itself and pytest internals). Otherwise all
    non-GhostTrace / non-stdlib files are traced.
    """
    if is_ghosttrace_frame(filename):
        return False
    if not filename:
        return False

    normalized = filename.replace("\\", "/").lower()
    if any(marker in normalized for marker in _ALWAYS_SKIP_MARKERS):
        return False

    if project_root:
        try:
            Path(filename).resolve().relative_to(Path(project_root).resolve())
            return True
        except (ValueError, OSError):
            return False

    return True


def normalize_path(filename: str | None) -> str | None:
    """Return a stable absolute path string, or None."""
    if not filename or (filename.startswith("<") and filename.endswith(">")):
        return filename
    try:
        return str(Path(filename).resolve())
    except OSError:
        return filename
