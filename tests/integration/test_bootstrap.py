"""End-to-end: bootstrap runner against example scripts."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from ghosttrace.engine.call_tree import CallTreeBuilder
from ghosttrace.runtime.events import EventType
from ghosttrace.storage.event_writer import read_events
from ghosttrace.storage.sessions import SessionMeta

ROOT = Path(__file__).resolve().parents[2]
BROKEN = ROOT / "examples" / "broken_checkout" / "checkout.py"
PASSING = ROOT / "examples" / "passing_checkout" / "checkout.py"


def _run_bootstrap(script: Path, session_dir: Path, project_root: Path) -> int:
    session_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "ghosttrace.runtime.bootstrap",
        "--session-id",
        session_dir.name,
        "--session-dir",
        str(session_dir),
        "--project-root",
        str(project_root),
        str(script),
    ]
    result = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    return result.returncode


def test_broken_checkout_records_failure(tmp_path):
    session_dir = tmp_path / "sessions" / "gt_broken"
    code = _run_bootstrap(BROKEN, session_dir, BROKEN.parent)
    assert code == 1

    events = read_events(session_dir / "events.jsonl")
    assert events[0].event_type == EventType.SESSION_START
    assert events[-1].event_type == EventType.SESSION_END
    assert events[-1].payload["exit_code"] == 1

    calls = [e.function for e in events if e.event_type == EventType.FUNCTION_CALL]
    assert "main" in calls
    assert "checkout" in calls
    assert "calculate_discount" in calls

    exceptions = [e for e in events if e.event_type == EventType.EXCEPTION]
    assert any(
        e.payload.get("exception_type") == "AssertionError"
        or "AssertionError" in str(e.payload.get("exception_type"))
        for e in exceptions
    )

    meta = SessionMeta.model_validate_json((session_dir / "metadata.json").read_text(encoding="utf-8"))
    assert meta.status == "failed"
    assert meta.exit_code == 1

    roots = CallTreeBuilder().build(events)
    rendered = "\n".join(r.render() for r in roots)
    assert "checkout" in rendered
    assert "calculate_discount" in rendered

    # Phase 2: failure should produce at least one locals snapshot.
    from ghosttrace.storage.snapshot_writer import read_snapshots

    snaps = read_snapshots(session_dir / "snapshots.jsonl")
    assert len(snaps) >= 1
    all_names = {v["name"] for s in snaps for v in s.get("variables", [])}
    # checkout() locals include subtotal / discount / total at failure unwind
    assert all_names & {"subtotal", "discount", "total", "cart"}


def test_passing_checkout_exit_zero(tmp_path):
    session_dir = tmp_path / "sessions" / "gt_pass"
    code = _run_bootstrap(PASSING, session_dir, PASSING.parent)
    assert code == 0

    events = read_events(session_dir / "events.jsonl")
    assert events[-1].payload["exit_code"] == 0
    meta = SessionMeta.model_validate_json((session_dir / "metadata.json").read_text(encoding="utf-8"))
    assert meta.status == "ok"


def test_target_output_preserved(tmp_path):
    session_dir = tmp_path / "sessions" / "gt_out"
    cmd = [
        sys.executable,
        "-m",
        "ghosttrace.runtime.bootstrap",
        "--session-id",
        "gt_out",
        "--session-dir",
        str(session_dir),
        "--project-root",
        str(PASSING.parent),
        str(PASSING),
    ]
    result = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    assert result.returncode == 0
    assert "total=" in result.stdout
