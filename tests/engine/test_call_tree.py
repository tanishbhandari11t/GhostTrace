"""Tests for call tree reconstruction."""

from __future__ import annotations

from ghosttrace.engine.call_tree import CallTreeBuilder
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


def _ret(eid, name, parent):
    return TraceEvent(
        event_id=eid,
        session_id="s",
        event_type=EventType.FUNCTION_RETURN,
        function=name,
        parent_event_id=parent,
    )


def test_nested_call_tree():
    events = [
        _call(1, "main"),
        _call(2, "checkout", parent=1),
        _call(3, "calculate_total", parent=2),
        _ret(4, "calculate_total", parent=3),
        _ret(5, "checkout", parent=2),
        _ret(6, "main", parent=1),
    ]
    roots = CallTreeBuilder().build(events)
    assert len(roots) == 1
    assert roots[0].function == "main"
    assert roots[0].children[0].function == "checkout"
    assert roots[0].children[0].children[0].function == "calculate_total"


def test_exception_annotates_node():
    events = [
        _call(1, "divide"),
        TraceEvent(
            event_id=2,
            session_id="s",
            event_type=EventType.EXCEPTION,
            function="divide",
            parent_event_id=1,
            payload={"exception_type": "ZeroDivisionError"},
        ),
    ]
    roots = CallTreeBuilder().build(events)
    assert roots[0].exception == "ZeroDivisionError"


def test_call_chain_at_exception():
    events = [
        _call(1, "main"),
        _call(2, "checkout", parent=1),
        TraceEvent(
            event_id=3,
            session_id="s",
            event_type=EventType.EXCEPTION,
            function="checkout",
            parent_event_id=2,
            payload={"exception_type": "AssertionError"},
        ),
    ]
    chain = CallTreeBuilder().call_chain(events)
    assert chain == ["main", "checkout"]


def test_render_tree():
    events = [
        _call(1, "a"),
        _call(2, "b", parent=1),
        _ret(3, "b", parent=2),
        _ret(4, "a", parent=1),
    ]
    roots = CallTreeBuilder().build(events)
    text = roots[0].render()
    assert "a()" in text
    assert "b()" in text
