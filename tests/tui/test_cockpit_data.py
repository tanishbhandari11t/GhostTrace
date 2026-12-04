"""Cockpit data loader tests (no Textual app run)."""

from __future__ import annotations

from pathlib import Path

from ghosttrace.runtime.events import EventType, TraceEvent, reset_event_id_counter
from ghosttrace.runtime.snapshots import CapturedVariable, FrameSnapshot
from ghosttrace.storage.event_writer import EventWriter
from ghosttrace.storage.sessions import SessionMeta, SessionStore
from ghosttrace.storage.snapshot_writer import SnapshotWriter
from ghosttrace.tui.data import CockpitData


def setup_function():
    reset_event_id_counter(1)


def test_load_latest_session(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    store = SessionStore(tmp_path / ".ghosttrace" / "sessions")
    sid = "gt_abcd1234"
    session_dir = store.root / sid
    session_dir.mkdir(parents=True)
    src = tmp_path / "app.py"
    src.write_text("def main():\n    total = -1\n    raise AssertionError(total)\n", encoding="utf-8")
    meta = SessionMeta(
        session_id=sid,
        project_path=str(tmp_path),
        target=str(src),
        status="failed",
        exit_code=1,
    )
    store.write_metadata(session_dir, meta)
    w = EventWriter(session_dir / "events.jsonl")
    w.write(TraceEvent(session_id=sid, event_type=EventType.SESSION_START, payload={}))
    w.write(
        TraceEvent(
            event_id=2,
            session_id=sid,
            event_type=EventType.FUNCTION_CALL,
            function="main",
            file=str(src),
            line=1,
        )
    )
    w.write(
        TraceEvent(
            event_id=3,
            session_id=sid,
            event_type=EventType.EXCEPTION,
            function="main",
            file=str(src),
            line=3,
            parent_event_id=2,
            payload={"exception_type": "AssertionError", "exception_message": "-1"},
        )
    )
    w.write(TraceEvent(event_id=4, session_id=sid, event_type=EventType.SESSION_END, payload={"exit_code": 1}))
    w.close()
    sw = SnapshotWriter(session_dir / "snapshots.jsonl")
    sw.write(
        FrameSnapshot(
            snapshot_id=1,
            event_id=3,
            function="main",
            file=str(src),
            line=3,
            variables=[CapturedVariable(name="total", value=-1)],
        )
    )
    sw.close()

    cockpit = CockpitData(tmp_path)
    state = cockpit.load_latest()
    assert state is not None
    assert state.active is not None
    assert state.active.session_id == sid
    assert state.report is not None
    assert state.failed is True
    assert 3 in state.inline_values
