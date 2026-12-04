"""Flight recorder throughput / memory micro-benchmark."""

from __future__ import annotations

import time
import tracemalloc

from ghosttrace.runtime.events import EventType, TraceEvent, reset_event_id_counter
from ghosttrace.runtime.recorder import FlightRecorder


def run(n_events: int = 50_000) -> dict:
    reset_event_id_counter(1)
    rec = FlightRecorder(max_events=10_000, max_bytes=2_000_000)
    tracemalloc.start()
    t0 = time.perf_counter()
    for i in range(n_events):
        rec.record(
            TraceEvent(
                session_id="bench",
                event_type=EventType.FUNCTION_CALL,
                function=f"f{i % 50}",
                file="bench.py",
                line=i % 200,
            )
        )
    elapsed = time.perf_counter() - t0
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # Prove the buffer stayed bounded after overflow.
    assert len(rec) <= 10_000
    assert rec.total_bytes <= 2_000_000 + 2_000

    return {
        "events_written": n_events,
        "events_retained": len(rec),
        "dropped": rec.dropped,
        "seconds": round(elapsed, 4),
        "events_per_sec": int(n_events / elapsed) if elapsed else 0,
        "peak_kib": round(peak / 1024, 1),
        "total_bytes_est": rec.total_bytes,
        "bounded": True,
    }


if __name__ == "__main__":
    result = run()
    for k, v in result.items():
        print(f"{k}: {v}")
