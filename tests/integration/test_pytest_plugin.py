"""Integration: pytest --ghosttrace captures failed test sessions."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "examples" / "pytest_demo"


def test_pytest_ghosttrace_captures_failure(tmp_path: Path):
    # Copy demo into an isolated temp project so sessions land there.
    import shutil

    project = tmp_path / "demo"
    shutil.copytree(
        DEMO,
        project,
        ignore=shutil.ignore_patterns(".ghosttrace", "__pycache__", ".pytest_cache"),
    )
    sessions = project / ".ghosttrace" / "sessions"

    # Keep rootdir inside the temp project.
    (project / "pytest.ini").write_text("[pytest]\ntestpaths = .\npythonpath = .\n", encoding="utf-8")
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "--rootdir",
        str(project),
        "--ghosttrace",
        "-q",
    ]
    result = subprocess.run(
        cmd,
        cwd=str(project),
        capture_output=True,
        text=True,
        env={
            **dict(__import__("os").environ),
            "PYTHONPATH": str(ROOT),
        },
    )
    assert result.returncode != 0
    assert "GhostTrace" in result.stdout or "GhostTrace" in result.stderr
    assert sessions.exists()
    session_dirs = [p for p in sessions.iterdir() if p.is_dir()]
    # Default: only failures kept → exactly one session for the failing test.
    assert len(session_dirs) == 1

    meta_path = session_dirs[0] / "metadata.json"
    meta = meta_path.read_text(encoding="utf-8")
    assert "test_checkout_total_positive" in meta
    assert '"source": "pytest"' in meta or '"source":"pytest"' in meta
    assert (session_dirs[0] / "events.jsonl").exists()

    # CLI report should work against that session.
    sid = session_dirs[0].name
    report = subprocess.run(
        [sys.executable, "-m", "ghosttrace.cli.main", "report", sid, "--json"],
        cwd=str(project),
        capture_output=True,
        text=True,
        env={**dict(__import__("os").environ), "PYTHONPATH": str(ROOT)},
    )
    assert report.returncode == 0
    assert "assertion_failure" in report.stdout or "failed" in report.stdout
