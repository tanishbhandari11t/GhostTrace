"""Tests for failure classification and context extraction."""

from __future__ import annotations

from ghosttrace.engine.exception_analyzer import ExceptionAnalyzer, FailureKind
from ghosttrace.runtime.events import EventType, TraceEvent, reset_event_id_counter


def setup_function():
    reset_event_id_counter(1)


def _call(eid, name, parent=None):
    return TraceEvent(
        event_id=eid,
        session_id="s",
        event_type=EventType.FUNCTION_CALL,
        function=name,
        file="app.py",
        line=1,
        parent_event_id=parent,
    )


def test_assertion_failure_classified():
    events = [
        _call(1, "main"),
        _call(2, "checkout", parent=1),
        TraceEvent(
            event_id=3,
            session_id="s",
            event_type=EventType.EXCEPTION,
            function="checkout",
            file="checkout.py",
            line=24,
            parent_event_id=2,
            payload={
                "exception_type": "AssertionError",
                "exception_message": "Expected a positive checkout total, got -600.0",
            },
        ),
    ]
    ctx = ExceptionAnalyzer().analyze(events)
    assert ctx.kind == FailureKind.ASSERTION_FAILURE
    assert ctx.location == "checkout.py:24"
    assert ctx.call_chain == ["main", "checkout"]


def test_python_exception_classified():
    events = [
        _call(1, "divide"),
        TraceEvent(
            event_id=2,
            session_id="s",
            event_type=EventType.EXCEPTION,
            function="divide",
            file="math.py",
            line=9,
            parent_event_id=1,
            payload={
                "exception_type": "ZeroDivisionError",
                "exception_message": "division by zero",
            },
        ),
    ]
    ctx = ExceptionAnalyzer().analyze(events)
    assert ctx.kind == FailureKind.PYTHON_EXCEPTION
    assert ctx.exception_type == "ZeroDivisionError"


def test_no_failure():
    events = [
        TraceEvent(
            event_id=1,
            session_id="s",
            event_type=EventType.SESSION_END,
            payload={"exit_code": 0},
        )
    ]
    ctx = ExceptionAnalyzer().analyze(events)
    assert ctx.kind == FailureKind.NONE


def test_prefers_located_exception_over_uncaught_wrapper():
    events = [
        TraceEvent(
            event_id=1,
            session_id="s",
            event_type=EventType.EXCEPTION,
            function="main",
            file="app.py",
            line=10,
            payload={"exception_type": "ValueError", "exception_message": "x"},
        ),
        TraceEvent(
            event_id=2,
            session_id="s",
            event_type=EventType.EXCEPTION,
            function="<module>",
            file="app.py",
            line=None,
            payload={
                "exception_type": "ValueError",
                "exception_message": "x",
                "uncaught": True,
            },
        ),
    ]
    ctx = ExceptionAnalyzer().analyze(events)
    assert ctx.line == 10
    assert ctx.function == "main"
    assert ctx.uncaught is True
