"""End-to-end: compare passing vs broken checkout sessions."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PASSING = ROOT / "examples" / "passing_checkout" / "checkout.py"
BROKEN = ROOT / "examples" / "broken_checkout" / "checkout.py"


def _bootstrap(script: Path, session_dir: Path, project_root: Path) -> int:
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
    return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True).returncode


def test_compare_passing_vs_failing(tmp_path: Path, monkeypatch):
    sessions = tmp_path / ".ghosttrace" / "sessions"
    pass_dir = sessions / "gt_pass"
    fail_dir = sessions / "gt_fail"

    assert _bootstrap(PASSING, pass_dir, PASSING.parent) == 0
    assert _bootstrap(BROKEN, fail_dir, BROKEN.parent) == 1

    monkeypatch.chdir(tmp_path)
    env = {**dict(__import__("os").environ), "PYTHONPATH": str(ROOT)}
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ghosttrace.cli.main",
            "compare",
            "gt_pass",
            "gt_fail",
            "--json",
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    data = json.loads(result.stdout)
    assert data["session_a"] == "gt_pass"
    assert data["session_b"] == "gt_fail"
    assert data["conclusive"] is True
    assert data["matched_functions"] >= 2
    assert data["match_ratio"] >= 0.5
    assert data["first_divergence"] is not None
    assert data["first_divergence"]["kind"] in {
        "value_change",
        "outcome",
        "return_type_change",
        "call_added",
        "call_removed",
    }
