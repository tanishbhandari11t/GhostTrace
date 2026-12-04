"""Unit tests for the read-only MCP query layer."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ghosttrace.engine.report import ReportBuilder
from ghosttrace.mcp.query import TraceQueryError, TraceQueryLayer
from ghosttrace.runtime.events import EventType, TraceEvent, reset_event_id_counter
from ghosttrace.storage.event_writer import EventWriter
from ghosttrace.storage.sessions import SessionMeta, SessionStore
from ghosttrace.storage.snapshot_writer import SnapshotWriter
from ghosttrace.runtime.snapshots import FrameSnapshot, CapturedVariable


def setup_function():
    reset_event_id_counter(1)


def _seed_session(root: Path, sid: str, *, failed: bool = True) -> None:
    store = SessionStore(root)
    session_dir = root / sid
    session_dir.mkdir(parents=True, exist_ok=True)
    meta = SessionMeta(
        session_id=sid,
        project_path=str(root),
        target="test_checkout.py::test_checkout_total_positive",
        status="failed" if failed else "ok",
        exit_code=1 if failed else 0,
        source="pytest",
        test_nodeid="test_checkout.py::test_checkout_total_positive",
    )
    store.write_metadata(session_dir, meta)
    writer = EventWriter(session_dir / "events.jsonl")
    writer.write(
        TraceEvent(
            session_id=sid,
            event_type=EventType.SESSION_START,
            payload={"target": meta.target},
        )
    )
    writer.write(
        TraceEvent(
            event_id=2,
            session_id=sid,
            event_type=EventType.FUNCTION_CALL,
            function="test_checkout_total_positive",
            file="test_checkout.py",
            line=12,
        )
    )
    writer.write(
        TraceEvent(
            event_id=3,
            session_id=sid,
            event_type=EventType.FUNCTION_CALL,
            function="checkout",
            file="checkout.py",
            line=10,
            parent_event_id=2,
        )
    )
    if failed:
        writer.write(
            TraceEvent(
                event_id=4,
                session_id=sid,
                event_type=EventType.EXCEPTION,
                function="test_checkout_total_positive",
                file="test_checkout.py",
                line=18,
                parent_event_id=2,
                payload={
                    "exception_type": "AssertionError",
                    "exception_message": "Expected positive, got -600",
                    "uncaught": True,
                },
            )
        )
    writer.write(
        TraceEvent(
            event_id=5,
            session_id=sid,
            event_type=EventType.SESSION_END,
            payload={"exit_code": 1 if failed else 0},
        )
    )
    writer.close()

    snap_writer = SnapshotWriter(session_dir / "snapshots.jsonl")
    snap = FrameSnapshot(
        snapshot_id=1,
        event_id=4,
        function="test_checkout_total_positive",
        file="test_checkout.py",
        line=18,
        variables=[
            CapturedVariable(name="total", value=-600.0),
            CapturedVariable(name="cart", value=[{"price": 900.0}]),
        ],
    )
    snap_writer.write(snap)
    snap_writer.close()


def test_list_and_latest(tmp_path: Path):
    root = tmp_path / "sessions"
    _seed_session(root, "gt_aaaabbbb")
    q = TraceQueryLayer(root)
    sessions = q.list_sessions()
    assert sessions[0]["session_id"] == "gt_aaaabbbb"
    latest = q.get_latest_trace()
    assert latest["session_id"] == "gt_aaaabbbb"
    assert latest["failure"]["kind"] == "assertion_failure"


def test_exception_and_chain_and_vars(tmp_path: Path):
    root = tmp_path / "sessions"
    _seed_session(root, "gt_ccccdddd")
    q = TraceQueryLayer(root)
    exc = q.get_exception_context("gt_ccccdddd")
    assert exc["failure"]["exception_type"] == "AssertionError"
    chain = q.get_call_chain("gt_ccccdddd")
    assert "test_checkout_total_positive" in chain["call_chain"]
    vars_ = q.get_variable_history("gt_ccccdddd", name="total")
    assert vars_["variables"][0]["value"] == -600.0


def test_invalid_session_id_rejected(tmp_path: Path):
    q = TraceQueryLayer(tmp_path / "sessions")
    with pytest.raises(TraceQueryError):
        q.get_exception_context("../evil")


def test_compare_and_first_divergence(tmp_path: Path):
    root = tmp_path / "sessions"
    _seed_session(root, "gt_aaaa0001", failed=False)
    _seed_session(root, "gt_bbbb0001", failed=True)
    q = TraceQueryLayer(root)
    diff = q.compare_traces("gt_aaaa0001", "gt_bbbb0001")
    assert diff["session_a"] == "gt_aaaa0001"
    assert "conclusive" in diff
    first = q.get_first_divergence("gt_aaaa0001", "gt_bbbb0001")
    assert "first_divergence" in first
