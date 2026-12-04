"""End-to-end: failure run produces redacted snapshots on disk."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ghosttrace.security.redaction import REDACTED
from ghosttrace.storage.snapshot_writer import read_snapshots

ROOT = Path(__file__).resolve().parents[2]


def test_failure_writes_snapshots(tmp_path):
    script = tmp_path / "fail_secret.py"
    script.write_text(
        "def blow_up():\n"
        "    password = 'should-not-leak'\n"
        "    api_key = 'tok_live_xxx'\n"
        "    subtotal = 1200\n"
        "    raise ValueError('boom')\n"
        "\n"
        "if __name__ == '__main__':\n"
        "    blow_up()\n",
        encoding="utf-8",
    )
    session_dir = tmp_path / "sessions" / "gt_snap"
    cmd = [
        sys.executable,
        "-m",
        "ghosttrace.runtime.bootstrap",
        "--session-id",
        "gt_snap",
        "--session-dir",
        str(session_dir),
        "--project-root",
        str(tmp_path),
        str(script),
    ]
    result = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    assert result.returncode == 1

    snaps = read_snapshots(session_dir / "snapshots.jsonl")
    assert len(snaps) >= 1

    # Flatten all captured variables across snapshots.
    vars_by_name: dict[str, dict] = {}
    for snap in snaps:
        for var in snap.get("variables", []):
            vars_by_name[var["name"]] = var

    assert "password" in vars_by_name
    assert vars_by_name["password"]["value"] == REDACTED
    assert vars_by_name["password"]["redacted"] is True
    assert "api_key" in vars_by_name
    assert vars_by_name["api_key"]["value"] == REDACTED
    assert vars_by_name["subtotal"]["value"] == 1200

    raw = (session_dir / "snapshots.jsonl").read_text(encoding="utf-8")
    assert "should-not-leak" not in raw
    assert "tok_live_xxx" not in raw
