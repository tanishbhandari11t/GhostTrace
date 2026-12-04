"""Compare bare Python vs GhostTrace flight-recorder overhead.

Uses a CPU-bound workload large enough that timer noise does not dominate.
Reports measured numbers only — no invented targets.
"""

from __future__ import annotations

import importlib.util
import tempfile
import time
import tracemalloc
from pathlib import Path

from ghosttrace.runtime.events import reset_event_id_counter
from ghosttrace.runtime.recorder import FlightRecorder
from ghosttrace.runtime.tracer import RuntimeTracer

WORKLOAD = '''
def work(n=200_000):
    total = 0
    for i in range(n):
        total += (i * i) % 97
        if i % 17 == 0:
            total ^= i
    return total
'''


def _load(tmp: Path):
    path = tmp / "workload.py"
    path.write_text(WORKLOAD, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("workload", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _median(samples: list[float]) -> float:
    s = sorted(samples)
    mid = len(s) // 2
    if len(s) % 2:
        return s[mid]
    return (s[mid - 1] + s[mid]) / 2


def _time_many(fn, repeats: int = 7) -> list[float]:
    fn()  # warmup
    samples = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        samples.append(time.perf_counter() - t0)
    return samples


def run() -> dict:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        mod = _load(tmp)

        bare_samples = _time_many(mod.work)
        bare = _median(bare_samples)

        rec = FlightRecorder(max_events=50_000, max_bytes=4_000_000)

        def traced_once():
            reset_event_id_counter(1)
            rec.clear()
            tracer = RuntimeTracer(
                "bench",
                project_root=str(tmp),
                recorder=rec,
                snapshot_on_exception=False,
            )
            tracer.start()
            try:
                return mod.work()
            finally:
                tracer.stop()

        tracemalloc.start()
        traced_samples = _time_many(traced_once)
        traced = _median(traced_samples)
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        overhead = ((traced / bare) - 1.0) * 100 if bare else 0.0

        return {
            "workload": "200k-iter CPU loop in one function",
            "bare_median_s": round(bare, 6),
            "traced_median_s": round(traced, 6),
            "overhead_percent": round(overhead, 1),
            "events_last_run": len(rec),
            "recorder_bytes_est": rec.total_bytes,
            "peak_traced_kib": round(peak / 1024, 1),
            "note": (
                "settrace overhead on tight loops is expected to be large; "
                "flight-recorder mode still pays per-call instrumentation cost. "
                "Prefer enabling GhostTrace around tests/failures, not hot loops."
            ),
        }


if __name__ == "__main__":
    result = run()
    for k, v in result.items():
        print(f"{k}: {v}")
