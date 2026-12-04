"""Investigation report builder tests."""

from __future__ import annotations

from pathlib import Path

from ghosttrace.engine.exception_analyzer import FailureKind
from ghosttrace.engine.report import ReportBuilder, find_suspicious_values
from ghosttrace.runtime.events import EventType, TraceEvent, reset_event_id_counter
from ghosttrace.storage.sessions import SessionMeta


def setup_function():
    reset_event_id_counter(1)


def test_suspicious_negative_total():
    findings = find_suspicious_values(
        [
            {"name": "subtotal", "value": 1200, "function": "checkout"},
            {"name": "discount", "value": 1800, "function": "checkout"},
            {"name": "total", "value": -600.0, "function": "checkout"},
        ]
    )
    names = {f.name for f in findings}
    assert "total" in names
    assert "discount" in names
    assert all(f.confidence.value == "heuristic" for f in findings)


def test_report_builder_end_to_end(tmp_path: Path):
    meta = SessionMeta(
        session_id="gt_test",
        project_path=str(tmp_path),
        target=str(tmp_path / "checkout.py"),
        status="failed",
        exit_code=1,
    )
    events = [
        TraceEvent(
            event_id=1,
            session_id="gt_test",
            event_type=EventType.FUNCTION_CALL,
            function="main",
            file=str(tmp_path / "checkout.py"),
            line=20,
        ),
        TraceEvent(
            event_id=2,
            session_id="gt_test",
            event_type=EventType.FUNCTION_CALL,
            function="checkout",
            file=str(tmp_path / "checkout.py"),
            line=10,
            parent_event_id=1,
        ),
        TraceEvent(
            event_id=3,
            session_id="gt_test",
            event_type=EventType.EXCEPTION,
            function="checkout",
            file=str(tmp_path / "checkout.py"),
            line=14,
            parent_event_id=2,
            payload={
                "exception_type": "AssertionError",
                "exception_message": "Expected positive, got -600",
            },
        ),
        TraceEvent(
            event_id=4,
            session_id="gt_test",
            event_type=EventType.SESSION_END,
            payload={"exit_code": 1},
        ),
    ]
    snapshots = [
        {
            "snapshot_id": 1,
            "function": "checkout",
            "file": str(tmp_path / "checkout.py"),
            "line": 14,
            "variables": [
                {"name": "subtotal", "value": 1200, "redacted": False},
                {"name": "discount", "value": 1800, "redacted": False},
                {"name": "total", "value": -600.0, "redacted": False},
            ],
        }
    ]
    report = ReportBuilder().build(
        meta=meta,
        events=events,
        snapshots=snapshots,
        session_dir=tmp_path / "gt_test",
    )
    assert report.failure.kind == FailureKind.ASSERTION_FAILURE
    assert report.call_chain == ["main", "checkout"]
    assert any(s.name == "total" for s in report.suspicious)
    assert any("heuristic" in n for n in report.notes)
    payload = report.to_dict()
    assert payload["failure"]["kind"] == "assertion_failure"
