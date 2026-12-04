"""Safe local-variable snapshot capture."""

from __future__ import annotations

import itertools
import types
from dataclasses import dataclass, field
from types import FrameType
from typing import Any

from ghosttrace.security.redaction import is_secret_name
from ghosttrace.security.serialization import SerializeResult, SnapshotLimits, safe_serialize

_snapshot_id_counter = itertools.count(1)


def next_snapshot_id() -> int:
    return next(_snapshot_id_counter)


def reset_snapshot_id_counter(start: int = 1) -> None:
    global _snapshot_id_counter
    _snapshot_id_counter = itertools.count(start)


# Locals we never bother capturing — interpreter / import noise.
_SKIP_LOCAL_NAMES = frozenset(
    {
        "__builtins__",
        "__annotations__",
        "__doc__",
        "__name__",
        "__package__",
        "__loader__",
        "__spec__",
        "__file__",
        "__cached__",
        "__path__",
    }
)

# Types we refuse even before safe_serialize (defense in depth).
_REFUSED_TYPES = (
    types.ModuleType,
    types.FunctionType,
    types.MethodType,
    types.BuiltinFunctionType,
    types.BuiltinMethodType,
    types.FrameType,
    types.TracebackType,
    types.CodeType,
    types.GeneratorType,
    types.CoroutineType,
    types.AsyncGeneratorType,
    type,
)


@dataclass
class CapturedVariable:
    name: str
    value: Any
    truncated: bool = False
    redacted: bool = False
    skipped: bool = False
    reason: str | None = None
    approx_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "truncated": self.truncated,
            "redacted": self.redacted,
            "skipped": self.skipped,
            "reason": self.reason,
        }


@dataclass
class FrameSnapshot:
    snapshot_id: int
    event_id: int | None
    function: str | None
    file: str | None
    line: int | None
    variables: list[CapturedVariable] = field(default_factory=list)
    truncated: bool = False
    total_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "event_id": self.event_id,
            "function": self.function,
            "file": self.file,
            "line": self.line,
            "truncated": self.truncated,
            "total_bytes": self.total_bytes,
            "variables": [v.to_dict() for v in self.variables],
        }


class SnapshotEngine:
    """Capture selected locals from a frame with hard size / safety bounds."""

    def __init__(self, limits: SnapshotLimits | None = None) -> None:
        self.limits = limits or SnapshotLimits()

    def sanitize(self, name: str, value: Any) -> SerializeResult:
        if isinstance(value, _REFUSED_TYPES):
            return SerializeResult(
                value={"__type__": type(value).__name__, "__skipped__": "refused_type"},
                skipped=True,
                reason="refused_type",
                approx_bytes=32,
            )
        return safe_serialize(value, name=name, limits=self.limits)

    def capture_locals(
        self,
        frame: FrameType,
        *,
        event_id: int | None = None,
        max_vars: int = 64,
    ) -> FrameSnapshot:
        """Capture ``frame.f_locals`` without invoking user getters."""
        snapshot = FrameSnapshot(
            snapshot_id=next_snapshot_id(),
            event_id=event_id,
            function=frame.f_code.co_name,
            file=frame.f_code.co_filename,
            line=frame.f_lineno,
        )

        try:
            # Materialize a shallow name/value list once. Values are references
            # already bound in the frame — we do not call descriptors to get them.
            items = list(frame.f_locals.items())
        except Exception:
            snapshot.truncated = True
            return snapshot

        total = 0
        for name, value in items:
            if name in _SKIP_LOCAL_NAMES:
                continue
            if name.startswith("__") and name.endswith("__"):
                continue
            if len(snapshot.variables) >= max_vars:
                snapshot.truncated = True
                break

            try:
                result = self.sanitize(name, value)
            except Exception:
                # Absolute last resort — never let snapshot capture crash tracing.
                result = SerializeResult(
                    value={"__skipped__": "sanitize_error"},
                    skipped=True,
                    reason="sanitize_error",
                    approx_bytes=32,
                )

            var = CapturedVariable(
                name=name,
                value=result.value,
                truncated=result.truncated,
                redacted=result.redacted or is_secret_name(name),
                skipped=result.skipped,
                reason=result.reason,
                approx_bytes=result.approx_bytes,
            )
            snapshot.variables.append(var)
            total += result.approx_bytes
            if total >= self.limits.max_snapshot_bytes:
                snapshot.truncated = True
                break

        snapshot.total_bytes = total
        return snapshot

    def capture_stack(
        self,
        frame: FrameType | None,
        *,
        event_id: int | None = None,
        max_frames: int = 8,
    ) -> list[FrameSnapshot]:
        """Walk ``f_back`` and snapshot up to *max_frames* frames."""
        out: list[FrameSnapshot] = []
        current = frame
        depth = 0
        while current is not None and depth < max_frames:
            out.append(self.capture_locals(current, event_id=event_id))
            current = current.f_back
            depth += 1
        return out
