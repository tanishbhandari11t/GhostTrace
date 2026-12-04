"""Tests for the TraceEvent model."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from ghosttrace.runtime.events import (
    EventType,
    TraceEvent,
    new_session_id,
    next_event_id,
    reset_event_id_counter,
)


@pytest.fixture(autouse=True)
def _reset_ids():
    reset_event_id_counter(1)
    yield
    reset_event_id_counter(1)


def test_event_types_cover_v01():
    assert EventType.FUNCTION_CALL.value == "function_call"
    assert EventType.FUNCTION_RETURN.value == "function_return"
    assert EventType.EXCEPTION.value == "exception"
    assert EventType.SNAPSHOT.value == "snapshot"


def test_create_function_call_event():
    event = TraceEvent(
        session_id="gt_test",
        event_type=EventType.FUNCTION_CALL,
        function="calculate_discount",
        file="checkout.py",
        line=12,
        parent_event_id=1,
    )
    assert event.event_id == 1
    assert event.session_id == "gt_test"
    assert event.function == "calculate_discount"
    assert event.timestamp_ns >= 0
    assert event.payload == {}


def test_event_ids_are_monotonic():
    a = TraceEvent(session_id="s", event_type=EventType.FUNCTION_CALL)
    b = TraceEvent(session_id="s", event_type=EventType.FUNCTION_RETURN)
    assert b.event_id == a.event_id + 1
    assert next_event_id() == b.event_id + 1


def test_json_roundtrip():
    event = TraceEvent(
        session_id="gt_round",
        event_type=EventType.EXCEPTION,
        function="divide",
        file="math.py",
        line=9,
        payload={"exception_type": "ZeroDivisionError", "exception_message": "division by zero"},
    )
    raw = event.to_json()
    restored = TraceEvent.from_json(raw)
    assert restored == event
    assert json.loads(raw)["event_type"] == "exception"


def test_dict_roundtrip():
    event = TraceEvent(
        session_id="gt_dict",
        event_type=EventType.FUNCTION_RETURN,
        function="add",
        payload={"return_type": "int"},
    )
    restored = TraceEvent.from_dict(event.to_dict())
    assert restored.event_type == EventType.FUNCTION_RETURN
    assert restored.payload["return_type"] == "int"


def test_rejects_blank_session_id():
    with pytest.raises(ValidationError):
        TraceEvent(session_id="   ", event_type=EventType.FUNCTION_CALL)


def test_rejects_non_dict_payload():
    with pytest.raises(ValidationError):
        TraceEvent(session_id="s", event_type=EventType.SNAPSHOT, payload="nope")  # type: ignore[arg-type]


def test_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        TraceEvent(session_id="s", event_type=EventType.FUNCTION_CALL, spooky=True)  # type: ignore[call-arg]


def test_new_session_id_format():
    sid = new_session_id()
    assert sid.startswith("gt_")
    assert len(sid) == 11
