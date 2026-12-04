"""Tests for call-sequence alignment."""

from __future__ import annotations

from ghosttrace.engine.trace_aligner import TraceAligner, align_calls, extract_call_sequence
from ghosttrace.runtime.events import EventType, TraceEvent, reset_event_id_counter


def setup_function():
    reset_event_id_counter(1)


def _call(eid, name, parent=None):
    return TraceEvent(
        event_id=eid,
        session_id="s",
        event_type=EventType.FUNCTION_CALL,
        function=name,
        file="x.py",
        line=1,
        parent_event_id=parent,
    )


def test_extract_skips_genexpr():
    events = [
        _call(1, "main"),
        _call(2, "<genexpr>", parent=1),
        _call(3, "checkout", parent=1),
    ]
    steps = extract_call_sequence(events)
    assert [s.function for s in steps] == ["main", "checkout"]


def test_align_identical():
    a = [_call(1, "main"), _call(2, "checkout", parent=1), _call(3, "calc", parent=2)]
    b = [_call(10, "main"), _call(11, "checkout", parent=10), _call(12, "calc", parent=11)]
    result = align_calls(extract_call_sequence(a), extract_call_sequence(b))
    assert result.matched == 3
    assert result.added == 0
    assert result.removed == 0
    assert result.match_ratio == 1.0


def test_align_detects_added_call():
    a = [_call(1, "main"), _call(2, "checkout", parent=1)]
    b = [
        _call(10, "main"),
        _call(11, "checkout", parent=10),
        _call(12, "extra", parent=11),
    ]
    result = TraceAligner().align(a, b)
    assert result.added == 1
    assert result.matched == 2


def test_align_detects_removed_call():
    a = [_call(1, "main"), _call(2, "helper", parent=1), _call(3, "checkout", parent=1)]
    b = [_call(10, "main"), _call(11, "checkout", parent=10)]
    result = TraceAligner().align(a, b)
    assert result.removed == 1
    assert result.matched == 2
