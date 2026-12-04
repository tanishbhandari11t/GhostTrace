"""Tests for the flight recorder ring buffer."""

from __future__ import annotations

import pytest

from ghosttrace.runtime.events import EventType, TraceEvent, reset_event_id_counter
from ghosttrace.runtime.recorder import FlightRecorder


def setup_function():
    reset_event_id_counter(1)


def _evt(n: int) -> TraceEvent:
    return TraceEvent(
        event_id=n,
        session_id="s",
        event_type=EventType.FUNCTION_CALL,
        function=f"f{n}",
    )


def test_records_in_order():
    rec = FlightRecorder(max_events=100)
    for i in range(1, 6):
        rec.record(_evt(i))
    snap = rec.snapshot()
    assert [e.event_id for e in snap] == [1, 2, 3, 4, 5]


def test_ring_buffer_discards_oldest():
    rec = FlightRecorder(max_events=3)
    for i in range(1, 6):
        rec.record(_evt(i))
    snap = rec.snapshot()
    assert [e.event_id for e in snap] == [3, 4, 5]
    assert len(rec) == 3
    assert rec.dropped >= 2


def test_byte_limit_evicts():
    rec = FlightRecorder(max_events=10_000, max_bytes=400)
    for i in range(1, 50):
        rec.record(_evt(i))
    assert rec.total_bytes <= 400 + 200  # allow one oversized tail event
    assert len(rec) < 50


def test_preserve_keeps_failure_window():
    rec = FlightRecorder(max_events=5)
    for i in range(1, 4):
        rec.record(_evt(i))
    preserved = rec.preserve()
    assert [e.event_id for e in preserved] == [1, 2, 3]
    for i in range(4, 20):
        rec.record(_evt(i))
    # Live buffer rotated, preserved copy intact.
    assert [e.event_id for e in rec.preserved()] == [1, 2, 3]
    assert rec.frozen is True


def test_empty_recorder_is_truthy():
    rec = FlightRecorder(max_events=10)
    assert len(rec) == 0
    assert bool(rec) is True
    assert (rec if rec is not None else None) is rec


def test_clear():
    rec = FlightRecorder(max_events=10)
    rec.record(_evt(1))
    rec.preserve()
    rec.clear()
    assert len(rec) == 0
    assert rec.frozen is False


def test_rejects_invalid_size():
    with pytest.raises(ValueError):
        FlightRecorder(max_events=0)
    with pytest.raises(ValueError):
        FlightRecorder(max_bytes=0)


def test_flush_jsonl(tmp_path):
    rec = FlightRecorder(max_events=10)
    rec.record(_evt(1))
    rec.record(_evt(2))
    path = tmp_path / "events.jsonl"
    assert rec.flush_jsonl(path) == 2
    assert path.read_text(encoding="utf-8").count("\n") == 2
