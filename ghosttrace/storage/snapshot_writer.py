"""Persist frame snapshots as JSONL."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TextIO

from ghosttrace.runtime.snapshots import FrameSnapshot


class SnapshotWriter:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh: TextIO = self.path.open("a", encoding="utf-8")
        self.count = 0

    def write(self, snapshot: FrameSnapshot) -> None:
        self._fh.write(json.dumps(snapshot.to_dict(), ensure_ascii=False))
        self._fh.write("\n")
        self._fh.flush()
        self.count += 1

    def close(self) -> None:
        if not self._fh.closed:
            self._fh.close()

    def __enter__(self) -> SnapshotWriter:
        return self

    def __exit__(self, *args) -> None:
        self.close()


def read_snapshots(path: Path | str) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    out: list[dict] = []
    with p.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out
