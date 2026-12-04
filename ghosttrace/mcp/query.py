"""Read-only query layer over local GhostTrace sessions.

All MCP tools go through this module. No writes, no shell, no code execution.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ghosttrace.engine.report import ReportBuilder
from ghosttrace.engine.trace_diff import TraceDiffEngine
from ghosttrace.storage.sessions import SessionMeta, SessionStore

_SESSION_ID_RE = re.compile(r"^gt_[0-9a-f]{8}$")


class TraceQueryError(ValueError):
    """Invalid or missing session request."""


def _validate_session_id(session_id: str) -> str:
    sid = (session_id or "").strip()
    if not _SESSION_ID_RE.match(sid):
        raise TraceQueryError(
            f"Invalid session_id {session_id!r}. Expected form gt_<8 hex chars>."
        )
    return sid


class TraceQueryLayer:
    """Safe read API for MCP tools."""

    def __init__(self, root: Path | str | None = None) -> None:
        if root is None:
            root = Path.cwd() / ".ghosttrace" / "sessions"
        self.store = SessionStore(root)

    def list_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 100))
        sessions = self.store.list_sessions()[:limit]
        return [
            {
                "session_id": s.session_id,
                "status": s.status,
                "exit_code": s.exit_code,
                "target": s.target,
                "started_at": s.started_at,
                "source": getattr(s, "source", "cli"),
                "test_nodeid": getattr(s, "test_nodeid", ""),
                "snapshot_count": getattr(s, "snapshot_count", 0),
            }
            for s in sessions
        ]

    def _load(self, session_id: str) -> tuple[SessionMeta, list, list]:
        sid = _validate_session_id(session_id)
        try:
            meta = self.store.read_metadata(sid)
        except FileNotFoundError as exc:
            raise TraceQueryError(f"Session not found: {sid}") from exc
        events = self.store.load_events(sid)
        snapshots = self.store.load_snapshots(sid)
        return meta, events, snapshots

    def _report(self, session_id: str) -> dict[str, Any]:
        meta, events, snapshots = self._load(session_id)
        report = ReportBuilder().build(
            meta=meta,
            events=events,
            snapshots=snapshots,
            session_dir=self.store.session_dir(session_id),
        )
        return report.to_dict()

    def get_latest_trace(self) -> dict[str, Any]:
        latest = self.store.latest()
        if latest is None:
            return {"error": "no_sessions", "message": "No GhostTrace sessions found."}
        return self._report(latest.session_id)

    def get_exception_context(self, session_id: str | None = None) -> dict[str, Any]:
        if session_id is None:
            latest = self.store.latest()
            if latest is None:
                return {"error": "no_sessions", "message": "No sessions found."}
            session_id = latest.session_id
        report = self._report(session_id)
        return {
            "session_id": report["session_id"],
            "failure": report["failure"],
            "notes": report["notes"],
            "suspicious": report["suspicious"],
        }

    def get_call_chain(self, session_id: str | None = None) -> dict[str, Any]:
        if session_id is None:
            latest = self.store.latest()
            if latest is None:
                return {"error": "no_sessions", "message": "No sessions found."}
            session_id = latest.session_id
        report = self._report(session_id)
        return {
            "session_id": report["session_id"],
            "call_chain": report["call_chain"],
            "call_tree_text": report.get("call_tree_text", ""),
        }

    def get_variable_history(
        self,
        session_id: str | None = None,
        *,
        name: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        if session_id is None:
            latest = self.store.latest()
            if latest is None:
                return {"error": "no_sessions", "message": "No sessions found."}
            session_id = latest.session_id
        limit = max(1, min(int(limit), 200))
        report = self._report(session_id)
        variables = report.get("variables", [])
        if name:
            variables = [v for v in variables if v.get("name") == name]
        return {
            "session_id": report["session_id"],
            "count": len(variables[:limit]),
            "variables": variables[:limit],
        }

    def compare_traces(self, session_a: str, session_b: str) -> dict[str, Any]:
        sid_a = _validate_session_id(session_a)
        sid_b = _validate_session_id(session_b)
        meta_a, events_a, snaps_a = self._load(sid_a)
        meta_b, events_b, snaps_b = self._load(sid_b)
        diff = TraceDiffEngine().compare(
            meta_a=meta_a,
            meta_b=meta_b,
            events_a=events_a,
            events_b=events_b,
            snapshots_a=snaps_a,
            snapshots_b=snaps_b,
        )
        return diff.to_dict()

    def get_first_divergence(self, session_a: str, session_b: str) -> dict[str, Any]:
        full = self.compare_traces(session_a, session_b)
        return {
            "session_a": full["session_a"],
            "session_b": full["session_b"],
            "conclusive": full["conclusive"],
            "reason": full["reason"],
            "first_divergence": full.get("first_divergence"),
            "match_ratio": full.get("match_ratio"),
        }
