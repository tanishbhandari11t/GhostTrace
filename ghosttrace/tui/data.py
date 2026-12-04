"""View-model helpers — load GhostTrace sessions into TUI-friendly structures."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ghosttrace.engine.report import ReportBuilder
from ghosttrace.engine.trace_diff import TraceDiffEngine
from ghosttrace.storage.sessions import SessionMeta, SessionStore


@dataclass
class CockpitState:
    sessions: list[SessionMeta] = field(default_factory=list)
    active: SessionMeta | None = None
    report: dict[str, Any] | None = None
    events: list[Any] = field(default_factory=list)
    snapshots: list[dict[str, Any]] = field(default_factory=list)
    source_lines: list[str] = field(default_factory=list)
    source_path: str | None = None
    inline_values: dict[int, list[str]] = field(default_factory=dict)  # 1-based line
    diff: dict[str, Any] | None = None
    project_name: str = ""
    python_version: str = ""

    @property
    def failed(self) -> bool:
        if self.active is None:
            return False
        return self.active.status != "ok"


class CockpitData:
    def __init__(self, cwd: Path | None = None) -> None:
        self.cwd = cwd or Path.cwd()
        self.store = SessionStore(self.cwd / ".ghosttrace" / "sessions")
        self.state = CockpitState(
            project_name=self.cwd.name,
            python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        )

    def refresh_sessions(self) -> list[SessionMeta]:
        self.state.sessions = self.store.list_sessions()
        return self.state.sessions

    def load_session(self, session_id: str) -> CockpitState:
        meta = self.store.read_metadata(session_id)
        events = self.store.load_events(session_id)
        snapshots = self.store.load_snapshots(session_id)
        report = ReportBuilder().build(
            meta=meta,
            events=events,
            snapshots=snapshots,
            session_dir=self.store.session_dir(session_id),
        )
        self.state.active = meta
        self.state.report = report.to_dict()
        self.state.events = events
        self.state.snapshots = snapshots
        self.state.diff = None

        # Source file from failure location or target
        src = report.failure.file
        if not src and meta.target and Path(meta.target).suffix == ".py":
            src = meta.target
        self.state.source_path = src
        self.state.source_lines = []
        self.state.inline_values = {}
        if src and Path(src).is_file():
            try:
                self.state.source_lines = Path(src).read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                self.state.source_lines = []

        # Inline values from snapshots / report variables
        for var in report.variables:
            line = var.get("line")
            name = var.get("name")
            if line is None or not name or str(name).startswith("@"):
                continue
            val = var.get("value")
            label = f"{name} = {val!r}"
            if len(label) > 40:
                label = label[:37] + "..."
            self.state.inline_values.setdefault(int(line), [])
            if label not in self.state.inline_values[int(line)]:
                self.state.inline_values[int(line)].append(label)

        # Auto-diff against nearest opposite-status session
        self._auto_diff(meta)
        return self.state

    def load_latest(self) -> CockpitState | None:
        self.refresh_sessions()
        if not self.state.sessions:
            self.state.active = None
            self.state.report = None
            return None
        return self.load_session(self.state.sessions[0].session_id)

    def _auto_diff(self, meta: SessionMeta) -> None:
        opposite = "ok" if meta.status != "ok" else "failed"
        other = next((s for s in self.state.sessions if s.session_id != meta.session_id and s.status == opposite), None)
        if other is None:
            other = next((s for s in self.state.sessions if s.session_id != meta.session_id), None)
        if other is None:
            return
        try:
            meta_b = meta
            meta_a = other if other.status == "ok" else meta
            meta_b = meta if meta.status != "ok" else other
            if meta_a.session_id == meta_b.session_id:
                return
            diff = TraceDiffEngine().compare(
                meta_a=meta_a,
                meta_b=meta_b,
                events_a=self.store.load_events(meta_a.session_id),
                events_b=self.store.load_events(meta_b.session_id),
                snapshots_a=self.store.load_snapshots(meta_a.session_id),
                snapshots_b=self.store.load_snapshots(meta_b.session_id),
            )
            self.state.diff = diff.to_dict()
        except Exception:
            self.state.diff = None

    def heuristic_insight(self) -> str:
        report = self.state.report
        if not report:
            return "Load a session to see insights."
        suspicious = report.get("suspicious") or []
        if suspicious:
            s = suspicious[0]
            return (
                f"Heuristic: {s.get('name')}={s.get('value')!r} — {s.get('reason')}. "
                "GhostTrace does not auto-edit source; verify against your tests."
            )
        fail = report.get("failure") or {}
        if fail.get("kind") == "assertion_failure":
            return (
                "Assertion failure captured. Inspect call chain and locals. "
                "No autonomous code fix is applied (by design)."
            )
        if fail.get("kind") == "python_exception":
            return f"Exception {fail.get('exception_type')}: {fail.get('message')}"
        return "No failure in this session. Compare with a failing run via Trace Diff."
