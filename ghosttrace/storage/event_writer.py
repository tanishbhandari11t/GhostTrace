"""JSONL event writer."""

from __future__ import annotations

from pathlib import Path
from typing import TextIO

from ghosttrace.runtime.events import TraceEvent


class EventWriter:
    """Append TraceEvents to a JSONL file."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh: TextIO = self.path.open("a", encoding="utf-8")

    def write(self, event: TraceEvent) -> None:
        self._fh.write(event.to_json())
        self._fh.write("\n")
        self._fh.flush()

    def close(self) -> None:
        if not self._fh.closed:
            self._fh.close()

    def __enter__(self) -> EventWriter:
        return self

    def __exit__(self, *args) -> None:
        self.close()


def read_events(path: Path | str) -> list[TraceEvent]:
    """Load all events from a JSONL file."""
    events: list[TraceEvent] = []
    p = Path(path)
    if not p.exists():
        return events
    with p.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            events.append(TraceEvent.from_json(line))
    return events
