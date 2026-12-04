"""Phase 3 CLI: report + clean against a real recorded failure."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BROKEN = ROOT / "examples" / "broken_checkout" / "checkout.py"


def _bootstrap(script: Path, session_dir: Path) -> None:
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
        str(script.parent),
        str(script),
    ]
    result = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    assert result.returncode == 1


def test_report_json_and_clean(tmp_path: Path, monkeypatch):
    sessions_root = tmp_path / ".ghosttrace" / "sessions"
    session_dir = sessions_root / "gt_phase3"
    _bootstrap(BROKEN, session_dir)

    monkeypatch.chdir(tmp_path)
    report_path = tmp_path / "report.json"
    cmd = [
        sys.executable,
        "-m",
        "ghosttrace.cli.main",
        "report",
        "gt_phase3",
        "--json",
        "--save",
        str(report_path),
    ]
    # Ensure the installed package is importable; use PYTHONPATH=ROOT
    env = {**dict(**{k: v for k, v in __import__("os").environ.items()}), "PYTHONPATH": str(ROOT)}
    result = subprocess.run(cmd, cwd=str(tmp_path), capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["failure"]["kind"] == "assertion_failure"
    assert data["failure"]["exception_type"] == "AssertionError"
    # Failure is raised in main() after checkout() returns — chain is at raise site.
    assert "main" in data["call_chain"]
    assert "checkout" in data["call_tree_text"]
    assert data["snapshot_count"] >= 1
    assert any(s["name"] in {"total", "discount"} for s in data["suspicious"])

    clean = subprocess.run(
        [
            sys.executable,
            "-m",
            "ghosttrace.cli.main",
            "clean",
            "--session",
            "gt_phase3",
            "--yes",
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        env=env,
    )
    assert clean.returncode == 0, clean.stderr
    assert not session_dir.exists()
