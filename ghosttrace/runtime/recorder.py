"""Bounded in-memory event buffer with failure-preserve semantics."""

from __future__ import annotations

import threading
from collections import deque
from pathlib import Path
from typing import Iterable

from ghosttrace.runtime.events import TraceEvent


def _estimate_event_bytes(event: TraceEvent) -> int:
    """Cheap size estimate for memory bounding (not wire-accurate)."""
    try:
        return len(event.to_json().encode("utf-8"))
    except Exception:
        return 256


class FlightRecorder:
    """Thread-safe ring buffer of recent TraceEvents.

    Bounds:
    - ``max_events`` — hard cap on event count
    - ``max_bytes`` — soft cap on estimated JSON payload size

    ``preserve()`` stores a frozen copy of the current window for failure
    investigation without blocking subsequent recording (snapshots still land).
    """

    def __init__(
        self,
        max_events: int = 10_000,
        max_bytes: int = 8_000_000,
    ) -> None:
        if max_events < 1:
            raise ValueError("max_events must be >= 1")
        if max_bytes < 1:
            raise ValueError("max_bytes must be >= 1")
        self._max_events = max_events
        self._max_bytes = max_bytes
        self._events: deque[TraceEvent] = deque()
        self._sizes: deque[int] = deque()
        self._total_bytes = 0
        self._lock = threading.RLock()
        self._preserved: list[TraceEvent] | None = None
        self._dropped = 0

    @property
    def max_events(self) -> int:
        return self._max_events

    @property
    def max_bytes(self) -> int:
        return self._max_bytes

    @property
    def frozen(self) -> bool:
        with self._lock:
            return self._preserved is not None

    @property
    def dropped(self) -> int:
        with self._lock:
            return self._dropped

    @property
    def total_bytes(self) -> int:
        with self._lock:
            return self._total_bytes

    def __len__(self) -> int:
        with self._lock:
            return len(self._events)

    def __bool__(self) -> bool:
        # Avoid falsy-empty pitfall when callers write `recorder or FlightRecorder()`.
        return True

    def record(self, event: TraceEvent) -> None:
        size = _estimate_event_bytes(event)
        with self._lock:
            self._events.append(event)
            self._sizes.append(size)
            self._total_bytes += size
            self._evict()

    def extend(self, events: Iterable[TraceEvent]) -> None:
        for event in events:
            self.record(event)

    def _evict(self) -> None:
        while self._events and (
            len(self._events) > self._max_events or self._total_bytes > self._max_bytes
        ):
            self._events.popleft()
            removed = self._sizes.popleft()
            self._total_bytes -= removed
            self._dropped += 1

    def snapshot(self) -> list[TraceEvent]:
        """Return a copy of the live buffer contents in order."""
        with self._lock:
            return list(self._events)

    def preserve(self) -> list[TraceEvent]:
        """Freeze a copy of the current window for failure investigation.

        First call wins — later preserve() calls are no-ops so the earliest
        failure context is kept.
        """
        with self._lock:
            if self._preserved is None:
                self._preserved = list(self._events)
            return list(self._preserved)

    def preserved(self) -> list[TraceEvent]:
        """Return the preserved failure window, or the live buffer if none."""
        with self._lock:
            if self._preserved is not None:
                return list(self._preserved)
            return list(self._events)

    def unfreeze(self) -> None:
        with self._lock:
            self._preserved = None

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
            self._sizes.clear()
            self._total_bytes = 0
            self._preserved = None

    def flush_jsonl(self, path: Path | str, *, preserved_only: bool = False) -> int:
        """Write events to a JSONL file. Returns event count."""
        events = self.preserved() if preserved_only else self.snapshot()
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as fh:
            for event in events:
                fh.write(event.to_json())
                fh.write("\n")
        return len(events)
