"""Tests for TraceDiffEngine."""

from __future__ import annotations

from ghosttrace.engine.trace_diff import TraceDiffEngine
from ghosttrace.runtime.events import EventType, TraceEvent, reset_event_id_counter
from ghosttrace.storage.sessions import SessionMeta


def setup_function():
    reset_event_id_counter(1)


def _meta(sid: str, status: str = "ok") -> SessionMeta:
    return SessionMeta(
        session_id=sid,
        project_path="/proj",
        target="app.py",
        status=status,
        exit_code=0 if status == "ok" else 1,
    )


def _call(eid, name, parent=None, session="s"):
    return TraceEvent(
        event_id=eid,
        session_id=session,
        event_type=EventType.FUNCTION_CALL,
        function=name,
        file="pricing.py",
        line=12,
        parent_event_id=parent,
    )


def _ret(eid, name, parent, session="s"):
    return TraceEvent(
        event_id=eid,
        session_id=session,
        event_type=EventType.FUNCTION_RETURN,
        function=name,
        parent_event_id=parent,
        payload={"return_type": "float"},
    )


def test_value_divergence_on_matched_calls():
    events_a = [
        _call(1, "main", session="a"),
        _call(2, "calculate_discount", parent=1, session="a"),
        _ret(3, "calculate_discount", 2, session="a"),
        _ret(4, "main", 1, session="a"),
    ]
    events_b = [
        _call(1, "main", session="b"),
        _call(2, "calculate_discount", parent=1, session="b"),
        _ret(3, "calculate_discount", 2, session="b"),
        _ret(4, "main", 1, session="b"),
    ]
    snaps_a = [
        {
            "function": "calculate_discount",
            "file": "pricing.py",
            "line": 12,
            "variables": [
                {"name": "subtotal", "value": 800},
                {"name": "discount", "value": 80},
            ],
        }
    ]
    snaps_b = [
        {
            "function": "calculate_discount",
            "file": "pricing.py",
            "line": 12,
            "variables": [
                {"name": "subtotal", "value": 1200},
                {"name": "discount", "value": 1800},
            ],
        }
    ]
    report = TraceDiffEngine().compare(
        meta_a=_meta("gt_a", "ok"),
        meta_b=_meta("gt_b", "failed"),
        events_a=events_a,
        events_b=events_b,
        snapshots_a=snaps_a,
        snapshots_b=snaps_b,
    )
    assert report.conclusive is True
    assert report.first_divergence is not None
    assert report.first_divergence.kind == "value_change"
    assert report.first_divergence.function == "calculate_discount"
    assert report.changed_values >= 1


def test_inconclusive_when_unrelated():
    events_a = [_call(1, "alpha", session="a"), _call(2, "beta", parent=1, session="a")]
    events_b = [_call(1, "zeta", session="b"), _call(2, "omega", parent=1, session="b")]
    report = TraceDiffEngine().compare(
        meta_a=_meta("gt_a"),
        meta_b=_meta("gt_b"),
        events_a=events_a,
        events_b=events_b,
    )
    assert report.conclusive is False
    assert "inconclusive" in report.reason


def test_added_call_divergence():
    events_a = [_call(1, "main", session="a"), _call(2, "checkout", parent=1, session="a")]
    events_b = [
        _call(1, "main", session="b"),
        _call(2, "checkout", parent=1, session="b"),
        _call(3, "audit_log", parent=2, session="b"),
    ]
    report = TraceDiffEngine().compare(
        meta_a=_meta("gt_a"),
        meta_b=_meta("gt_b"),
        events_a=events_a,
        events_b=events_b,
    )
    assert report.conclusive is True
    assert report.first_divergence is not None
    assert report.first_divergence.kind == "call_added"
    assert report.first_divergence.function == "audit_log"
