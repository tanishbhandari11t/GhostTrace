"""Persisted session files must not contain plaintext secrets."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ghosttrace.security.redaction import REDACTED
from ghosttrace.storage.event_writer import read_events
from ghosttrace.storage.snapshot_writer import read_snapshots

ROOT = Path(__file__).resolve().parents[2]

SECRETS = (
    "super-secret-password-value",
    "sk_live_51HTESTSECRETKEY000",
    "ghp_PERSISTENCE_TEST_TOKEN_001234567890",
    "AKIAIOSFODNN7PERSIST1",
)


def test_secrets_never_reach_disk(tmp_path: Path):
    script = tmp_path / "leaky.py"
    script.write_text(
        "def explode():\n"
        f"    password = '{SECRETS[0]}'\n"
        f"    stripe_key = '{SECRETS[1]}'\n"
        f"    note = 'token={SECRETS[2]}'\n"
        f"    aws = '{SECRETS[3]}'\n"
        "    config = __import__('os').environ\n"
        "    raise RuntimeError(f'fail with {stripe_key}')\n"
        "\n"
        "if __name__ == '__main__':\n"
        "    explode()\n",
        encoding="utf-8",
    )

    session_dir = tmp_path / "sessions" / "gt_secure"
    cmd = [
        sys.executable,
        "-m",
        "ghosttrace.runtime.bootstrap",
        "--session-id",
        "gt_secure",
        "--session-dir",
        str(session_dir),
        "--project-root",
        str(tmp_path),
        str(script),
    ]
    result = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    assert result.returncode == 1

    # Scan every persisted artifact for plaintext secrets.
    for path in session_dir.rglob("*"):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for secret in SECRETS:
            assert secret not in text, f"{secret!r} leaked into {path.name}"

    snaps = read_snapshots(session_dir / "snapshots.jsonl")
    assert snaps, "expected at least one snapshot on failure"

    flat = {v["name"]: v for s in snaps for v in s.get("variables", [])}
    assert flat["password"]["value"] == REDACTED
    assert flat["password"]["redacted"] is True
    # stripe_key name may not match *_key patterns exactly — value pattern must catch it.
    assert flat["stripe_key"]["value"] == REDACTED
    assert flat["aws"]["value"] == REDACTED
    assert flat["config"]["value"] == REDACTED

    events = read_events(session_dir / "events.jsonl")
    for event in events:
        blob = str(event.payload)
        for secret in SECRETS:
            assert secret not in blob
