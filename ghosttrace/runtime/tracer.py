"""Python runtime instrumentation via sys.settrace."""

from __future__ import annotations

import os
import sys
import threading
from abc import ABC, abstractmethod
from types import FrameType
from typing import Any, Callable

from ghosttrace.runtime.events import EventType, TraceEvent
from ghosttrace.runtime.filters import normalize_path, should_trace_file
from ghosttrace.runtime.recorder import FlightRecorder
from ghosttrace.runtime.snapshots import FrameSnapshot, SnapshotEngine
from ghosttrace.security.redaction import scrub_text
from ghosttrace.security.serialization import SnapshotLimits

EventSink = Callable[[TraceEvent], None]
SnapshotSink = Callable[[FrameSnapshot], None]


class TracerBackend(ABC):
    """Instrumentation backend abstraction."""

    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...


class SettraceBackend(TracerBackend):
    """sys.settrace-based tracer.

    Captures function_call, function_return, and exception events.
    On exception, optionally captures a safe locals snapshot.
    """

    def __init__(
        self,
        session_id: str,
        sink: EventSink,
        *,
        project_root: str | None = None,
        capture_returns: bool = True,
        snapshot_engine: SnapshotEngine | None = None,
        snapshot_sink: SnapshotSink | None = None,
        snapshot_on_exception: bool = True,
    ) -> None:
        self.session_id = session_id
        self.sink = sink
        self.project_root = project_root
        self.capture_returns = capture_returns
        self.snapshot_engine = snapshot_engine
        self.snapshot_sink = snapshot_sink
        self.snapshot_on_exception = snapshot_on_exception
        self._active = False
        self._pid = os.getpid()
        self._stacks: dict[int, list[int]] = {}
        self._lock = threading.RLock()

    def start(self) -> None:
        self._active = True
        sys.settrace(self._global_trace)
        threading.settrace(self._global_trace)

    def stop(self) -> None:
        self._active = False
        sys.settrace(None)
        threading.settrace(None)
        with self._lock:
            self._stacks.clear()

    def _global_trace(self, frame: FrameType, event: str, arg: Any):
        """Handle scope entry. In CPython, 'call' is delivered here — not to the local tracer."""
        if not self._active:
            return None
        try:
            if event != "call":
                return None
            filename = frame.f_code.co_filename
            if not should_trace_file(filename, self.project_root):
                return None
            self._on_call(frame)
            return self._local_trace
        except Exception:
            return None

    def _local_trace(self, frame: FrameType, event: str, arg: Any):
        """Handle events inside a traced frame (return / exception / nested call)."""
        if not self._active:
            return None
        try:
            if event == "call":
                filename = frame.f_code.co_filename
                if not should_trace_file(filename, self.project_root):
                    return None
                self._on_call(frame)
                return self._local_trace
            if event == "return":
                self._on_return(frame, arg)
            elif event == "exception":
                self._on_exception(frame, arg)
        except Exception:
            pass
        return self._local_trace

    def _on_call(self, frame: FrameType) -> None:
        thread_id = threading.get_ident()
        with self._lock:
            stack = self._stacks.setdefault(thread_id, [])
            parent = stack[-1] if stack else None

        event = TraceEvent(
            session_id=self.session_id,
            event_type=EventType.FUNCTION_CALL,
            process_id=self._pid,
            thread_id=thread_id,
            function=frame.f_code.co_name,
            file=normalize_path(frame.f_code.co_filename),
            line=frame.f_lineno,
            parent_event_id=parent,
            payload={"code_line": frame.f_code.co_firstlineno},
        )
        with self._lock:
            self._stacks.setdefault(thread_id, []).append(event.event_id)
        self.sink(event)

    def _on_return(self, frame: FrameType, value: Any) -> None:
        if not self.capture_returns:
            return
        thread_id = threading.get_ident()
        with self._lock:
            stack = self._stacks.get(thread_id, [])
            parent = stack[-1] if stack else None
            if stack:
                stack.pop()

        event = TraceEvent(
            session_id=self.session_id,
            event_type=EventType.FUNCTION_RETURN,
            process_id=self._pid,
            thread_id=thread_id,
            function=frame.f_code.co_name,
            file=normalize_path(frame.f_code.co_filename),
            line=frame.f_lineno,
            parent_event_id=parent,
            payload={"return_type": type(value).__name__},
        )
        self.sink(event)

    def _on_exception(self, frame: FrameType, arg: Any) -> None:
        thread_id = threading.get_ident()
        with self._lock:
            stack = self._stacks.get(thread_id, [])
            parent = stack[-1] if stack else None
            stack_depth = len(stack)

        exc_type, exc_value, _exc_tb = arg
        raw_message = str(exc_value) if exc_value is not None else ""
        payload: dict[str, Any] = {
            "exception_type": getattr(exc_type, "__name__", str(exc_type)),
            # Scrub secret-shaped substrings out of exception text before persistence.
            "exception_message": scrub_text(raw_message),
            "stack_depth": stack_depth,
        }

        event = TraceEvent(
            session_id=self.session_id,
            event_type=EventType.EXCEPTION,
            process_id=self._pid,
            thread_id=thread_id,
            function=frame.f_code.co_name,
            file=normalize_path(frame.f_code.co_filename),
            line=frame.f_lineno,
            parent_event_id=parent,
            payload=payload,
        )
        self.sink(event)
        self._maybe_snapshot(frame, event.event_id)

    def _maybe_snapshot(self, frame: FrameType, event_id: int) -> None:
        if not self.snapshot_on_exception or self.snapshot_engine is None:
            return
        try:
            snap = self.snapshot_engine.capture_locals(frame, event_id=event_id)
            # Also emit a SNAPSHOT TraceEvent so the call timeline references it.
            self.sink(
                TraceEvent(
                    session_id=self.session_id,
                    event_type=EventType.SNAPSHOT,
                    process_id=self._pid,
                    thread_id=threading.get_ident(),
                    function=snap.function,
                    file=normalize_path(snap.file) if snap.file else None,
                    line=snap.line,
                    parent_event_id=event_id,
                    payload={
                        "snapshot_id": snap.snapshot_id,
                        "variable_count": len(snap.variables),
                        "truncated": snap.truncated,
                        "total_bytes": snap.total_bytes,
                    },
                )
            )
            if self.snapshot_sink is not None:
                self.snapshot_sink(snap)
        except Exception:
            pass


class RuntimeTracer:
    """High-level tracer that owns a backend, recorder, and snapshot engine."""

    def __init__(
        self,
        session_id: str,
        *,
        project_root: str | None = None,
        recorder: FlightRecorder | None = None,
        extra_sink: EventSink | None = None,
        snapshot_sink: SnapshotSink | None = None,
        snapshot_limits: SnapshotLimits | None = None,
        snapshot_on_exception: bool = True,
        backend: str = "settrace",
    ) -> None:
        self.session_id = session_id
        self.project_root = project_root
        # Do not use `recorder or ...` — empty FlightRecorder used to be falsy.
        self.recorder = recorder if recorder is not None else FlightRecorder()
        self.extra_sink = extra_sink
        self.snapshot_sink = snapshot_sink
        self.snapshot_engine = SnapshotEngine(limits=snapshot_limits)
        self.snapshot_on_exception = snapshot_on_exception
        self.snapshots: list[FrameSnapshot] = []
        self._backend_name = backend
        self._backend: TracerBackend | None = None
        self._started = False

    def _emit(self, event: TraceEvent) -> None:
        self.recorder.record(event)
        if event.event_type == EventType.EXCEPTION:
            # First exception freezes a copy of the window for investigation.
            # Live recording continues so SNAPSHOT events still land.
            self.recorder.preserve()
        if self.extra_sink is not None:
            try:
                self.extra_sink(event)
            except Exception:
                pass

    def _on_snapshot(self, snap: FrameSnapshot) -> None:
        self.snapshots.append(snap)
        if self.snapshot_sink is not None:
            try:
                self.snapshot_sink(snap)
            except Exception:
                pass

    def start(self) -> None:
        if self._started:
            return
        if self._backend_name != "settrace":
            raise ValueError(
                f"Unsupported backend '{self._backend_name}'. "
                "Only 'settrace' is implemented. "
                "sys.monitoring lands in a later phase."
            )
        self._backend = SettraceBackend(
            session_id=self.session_id,
            sink=self._emit,
            project_root=self.project_root,
            snapshot_engine=self.snapshot_engine,
            snapshot_sink=self._on_snapshot,
            snapshot_on_exception=self.snapshot_on_exception,
        )
        self._backend.start()
        self._started = True

    def stop(self) -> None:
        if not self._started or self._backend is None:
            return
        self._backend.stop()
        self._started = False

    def __enter__(self) -> RuntimeTracer:
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop()
