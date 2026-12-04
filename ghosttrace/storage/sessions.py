"""Session metadata and local storage layout."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ghosttrace.runtime.events import new_session_id
from ghosttrace.storage.event_writer import read_events


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SessionMeta(BaseModel):
    session_id: str
    project_path: str
    target: str = ""
    started_at: str = Field(default_factory=_utc_now)
    ended_at: str | None = None
    exit_code: int | None = None
    status: str = "running"
    mode: str = "flight-recorder"
    argv: list[str] = Field(default_factory=list)
    snapshot_count: int = 0
    test_nodeid: str = ""
    source: str = "cli"  # cli | pytest

    def mark_ended(self) -> None:
        self.ended_at = _utc_now()


class SessionStore:
    """Manages ``.ghosttrace/sessions/<id>/`` directories."""

    def __init__(self, root: Path | str | None = None) -> None:
        if root is None:
            root = Path.cwd() / ".ghosttrace" / "sessions"
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def create(self, *, project_path: str | None = None, target: str = "") -> tuple[str, Path]:
        session_id = new_session_id()
        session_dir = self.root / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        meta = SessionMeta(
            session_id=session_id,
            project_path=project_path or str(Path.cwd()),
            target=target,
        )
        self.write_metadata(session_dir, meta)
        return session_id, session_dir

    def write_metadata(self, session_dir: Path, meta: SessionMeta) -> None:
        path = session_dir / "metadata.json"
        path.write_text(meta.model_dump_json(indent=2), encoding="utf-8")

    def read_metadata(self, session_id: str) -> SessionMeta:
        path = self.root / session_id / "metadata.json"
        return SessionMeta.model_validate_json(path.read_text(encoding="utf-8"))

    def session_dir(self, session_id: str) -> Path:
        return self.root / session_id

    def list_sessions(self) -> list[SessionMeta]:
        sessions: list[SessionMeta] = []
        if not self.root.exists():
            return sessions
        for child in sorted(self.root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            meta_path = child / "metadata.json"
            if meta_path.exists():
                try:
                    sessions.append(
                        SessionMeta.model_validate_json(meta_path.read_text(encoding="utf-8"))
                    )
                except Exception:
                    continue
        return sessions

    def latest(self) -> SessionMeta | None:
        sessions = self.list_sessions()
        return sessions[0] if sessions else None

    def load_events(self, session_id: str):
        return read_events(self.root / session_id / "events.jsonl")

    def load_snapshots(self, session_id: str) -> list[dict]:
        from ghosttrace.storage.snapshot_writer import read_snapshots

        return read_snapshots(self.root / session_id / "snapshots.jsonl")

    @staticmethod
    def resolve_ghosttrace_root(cwd: Path | None = None) -> Path:
        base = cwd or Path.cwd()
        return base / ".ghosttrace"
