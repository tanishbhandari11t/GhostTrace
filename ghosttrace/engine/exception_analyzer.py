"""Classify and extract failure context from recorded sessions."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from ghosttrace.engine.call_tree import CallTreeBuilder
from ghosttrace.runtime.events import EventType, TraceEvent


class FailureKind(str, Enum):
    """How GhostTrace classifies a session failure.

    Distinguishes real exceptions from assertion failures. Heuristic findings
    are never promoted to this enum — they live on InvestigationReport separately.
    """

    NONE = "none"
    PYTHON_EXCEPTION = "python_exception"
    ASSERTION_FAILURE = "assertion_failure"
    SYSTEM_EXIT = "system_exit"
    UNKNOWN = "unknown"


_ASSERTION_TYPES = frozenset(
    {
        "AssertionError",
        "unittest.case.AssertionError",
    }
)


@dataclass
class FailureContext:
    kind: FailureKind
    exception_type: str | None = None
    message: str = ""
    file: str | None = None
    line: int | None = None
    function: str | None = None
    event_id: int | None = None
    uncaught: bool = False
    call_chain: list[str] = field(default_factory=list)

    @property
    def location(self) -> str:
        if self.file and self.line is not None:
            return f"{Path(self.file).name}:{self.line}"
        if self.file:
            return str(self.file)
        return "?"


class ExceptionAnalyzer:
    """Turn raw events into a structured FailureContext."""

    def analyze(self, events: list[TraceEvent]) -> FailureContext:
        exceptions = [e for e in events if e.event_type == EventType.EXCEPTION]
        if not exceptions:
            # No exception events — check session_end for non-zero exit.
            end = next(
                (e for e in reversed(events) if e.event_type == EventType.SESSION_END),
                None,
            )
            if end and end.payload.get("exit_code", 0) not in (0, None):
                return FailureContext(
                    kind=FailureKind.UNKNOWN,
                    message=f"Process exited with code {end.payload.get('exit_code')}",
                    call_chain=CallTreeBuilder().call_chain(events),
                )
            return FailureContext(kind=FailureKind.NONE)

        # Prefer the first frame-level exception over the synthetic uncaught wrapper
        # when both exist — it has the real source location.
        primary = self._select_primary(exceptions)
        exc_type = str(primary.payload.get("exception_type") or "Exception")
        message = str(primary.payload.get("exception_message") or "")
        uncaught = bool(primary.payload.get("uncaught", False))

        kind = self._classify(exc_type, message)
        # Build the chain from events up to and including the primary failure,
        # so later synthetic uncaught wrappers cannot erase it.
        prefix = [e for e in events if e.event_id <= primary.event_id]
        chain = CallTreeBuilder().call_chain(prefix)
        if not chain and primary.function:
            chain = [primary.function]

        return FailureContext(
            kind=kind,
            exception_type=exc_type,
            message=message,
            file=primary.file,
            line=primary.line,
            function=primary.function,
            event_id=primary.event_id,
            uncaught=uncaught or any(e.payload.get("uncaught") for e in exceptions),
            call_chain=chain,
        )

    def _select_primary(self, exceptions: list[TraceEvent]) -> TraceEvent:
        # Prefer events with a concrete source line that are not the bootstrap wrapper.
        with_location = [
            e
            for e in exceptions
            if e.line is not None and e.function not in (None, "<module>")
            and not e.payload.get("uncaught")
        ]
        if with_location:
            return with_location[0]
        with_line = [e for e in exceptions if e.line is not None and not e.payload.get("uncaught")]
        if with_line:
            return with_line[0]
        # Fall back to first non-uncaught, else last (often the uncaught summary).
        non_uncaught = [e for e in exceptions if not e.payload.get("uncaught")]
        return non_uncaught[0] if non_uncaught else exceptions[-1]

    def _classify(self, exc_type: str, message: str) -> FailureKind:
        short = exc_type.rsplit(".", 1)[-1]
        if short in _ASSERTION_TYPES or exc_type in _ASSERTION_TYPES:
            return FailureKind.ASSERTION_FAILURE
        if short in {"SystemExit", "KeyboardInterrupt"}:
            return FailureKind.SYSTEM_EXIT
        if short == "BaseException" and "SystemExit" in message:
            return FailureKind.SYSTEM_EXIT
        return FailureKind.PYTHON_EXCEPTION

    def recent_before_failure(
        self,
        events: list[TraceEvent],
        *,
        limit: int = 12,
    ) -> list[TraceEvent]:
        """Return the last *limit* interesting events at/before the primary failure."""
        exceptions = [e for e in events if e.event_type == EventType.EXCEPTION]
        if not exceptions:
            return events[-limit:]

        primary = self._select_primary(exceptions)
        cutoff_id = primary.event_id
        window = [e for e in events if e.event_id <= cutoff_id]
        interesting = [
            e
            for e in window
            if e.event_type
            in {
                EventType.FUNCTION_CALL,
                EventType.FUNCTION_RETURN,
                EventType.EXCEPTION,
                EventType.SNAPSHOT,
            }
        ]
        return interesting[-limit:]
